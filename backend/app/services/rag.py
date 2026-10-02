"""Phase 2 — retrieval-augmented extraction for large ESG documents.

Real ESG reports run 50-120 dense pages — far more text than the free-tier LLM
token budget allows in one request, and truncation just discards the pages that
hold most KPI values. Instead of report-specific windowing heuristics, we use
retrieval:

  1. chunk   — split the document into ~1k-char, line-aligned pieces (overlap
               keeps table/paragraph context across cuts),
  2. embed   — encode every chunk with a lightweight local embedding model
               (fastembed + BAAI/bge-small-en-v1.5: no GPU, no API key),
  3. retrieve— run one search query per KPI, built straight from the KPI
               registry (labels + units + descriptions double as queries),
  4. assemble— concatenate the top chunks (deduplicated, capped at a token-safe
               character budget) into a compact context and feed it to the
               existing LLM extraction, unchanged.

Everything here is generic — no report- or company-specific knowledge. The
chunking/ranking/merge functions are pure and unit-tested without touching the
embedding model (fastembed is imported lazily so tests run offline).
"""

import re

import numpy as np

# --------------------------------------------------------------------------
# Tunables (all character budgets stay well inside the 8k-token free-tier cap).
# --------------------------------------------------------------------------
EMBED_MODEL_NAME = "BAAI/bge-small-en-v1.5"   # 384-dim, English, ~130MB weights
EMBED_DIM = 384
CHUNK_CHARS = 1000          # retrieval-sized chunks (~250 tokens each)
CHUNK_OVERLAP = 150         # context carried across a cut (~2 lines)
TOP_K_PER_QUERY = 4         # chunks considered per KPI query before dedup
RAG_CONTEXT_BUDGET_CHARS = 22_000   # ≈5.5k input tokens; safe under 8k TPM
SINGLE_PASS_CHARS = 18_000  # documents no larger than this skip RAG entirely
MIN_NONZERO_KPIS = 6        # below this, run the coverage-sweep fallback
SECTION_MARKER = "--- SECTION ---"

_model = None


# --------------------------------------------------------------------------
# Embeddings (lazy — the module stays importable without fastembed installed)
# --------------------------------------------------------------------------
def embedding_model():
    """Lazy singleton embedding model (fastembed is only imported on first use)."""
    global _model
    if _model is None:
        from fastembed import TextEmbedding

        _model = TextEmbedding(model_name=EMBED_MODEL_NAME)
    return _model


def embed_texts(texts: list[str]) -> list[np.ndarray]:
    """Encode texts with the local model → list of float32 vectors."""
    return [np.asarray(v, dtype=np.float32) for v in embedding_model().embed(texts)]


def warmup() -> None:
    """Download/load the embedding model at startup (best effort, harmless)."""
    try:
        embed_texts(["warmup"])
    except Exception as exc:  # pragma: no cover - network-dependent
        print(f"Warning: embedding model warmup failed: {exc}")


# --------------------------------------------------------------------------
# Pure helpers (unit-tested, no model required)
# --------------------------------------------------------------------------
def split_text(
    text: str,
    chunk_chars: int = CHUNK_CHARS,
    overlap: int = CHUNK_OVERLAP,
) -> list[str]:
    """Split a document into ~chunk_chars pieces on line boundaries with overlap.

    Line-based (rather than character-window) splitting keeps table rows intact
    on one chunk; the overlap carries context across each cut.
    """
    lines = [ln for ln in (l.strip() for l in re.split(r"\n+", text)) if ln]
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for line in lines:
        # A single very long line (paragraph with no newlines): hard-wrap it.
        while len(line) > chunk_chars:
            if current:
                chunks.append("\n".join(current))
                current, current_len = [], 0
            head, line = line[:chunk_chars], line[chunk_chars:]
            chunks.append(head)
        if current and current_len + len(line) + 1 > chunk_chars:
            joined = "\n".join(current)
            chunks.append(joined)
            keep = joined[-overlap:].strip() if overlap else ""
            current = [keep] if keep else []
            current_len = len(keep) + 1
        current.append(line)
        current_len += len(line) + 1
    if current:
        chunks.append("\n".join(current))
    return [c for c in chunks if c.strip()]


def kpi_queries() -> dict[str, str]:
    """One retrieval query per KPI, derived from the registry itself."""
    from app.services.kpi_registry import KPIS

    return {
        k["key"]: f'{k["label"]} ({k["unit"]}): {k["description"]}'
        for k in KPIS
    }


def _normalize(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(norms == 0, 1, norms)


def score_chunks(
    query_embeddings: list[np.ndarray],
    chunk_embeddings: list[np.ndarray],
) -> np.ndarray:
    """Cosine similarity matrix `(n_queries x n_chunks)` from embedded inputs."""
    queries = _normalize(np.stack(query_embeddings))
    chunks = _normalize(np.stack(chunk_embeddings))
    return queries @ chunks.T


def select_chunks(
    sim_matrix: np.ndarray,
    chunk_texts: list[str],
    top_k: int = TOP_K_PER_QUERY,
    budget_chars: int = RAG_CONTEXT_BUDGET_CHARS,
    queries: list[tuple[str, str, int]] | None = None,
) -> tuple[str, dict[int, float]]:
    """Pick the most relevant chunks across all queries, dedupe, cap by budget.

    Two-phase selection guarantees *coverage* as well as relevance:

    1. **Per-query best** — every KPI query reserves its single best chunk
       (deduplicated, so a multi-KPI page counts once). This prevents a KPI
       whose best chunk is only mid-ranking globally from dropping out of the
       context entirely. When ``queries`` = ``[(key, pillar, row), ...]`` (row =
       the query's row in ``sim_matrix``) is given, phase-1 budgets are split by
       pillar using the registry weights, so the
       underestimated, so the last-registered pillar (G) can no longer be
       starved of its share if the earlier pillars exhaust the budget first.
    2. **Relevance fill** — the remaining budget is filled by global best
       score across all queries.

    A chunk counts for phase 1 only if it is among the top ``top_k`` results
    for its query (keeps unrelated noise out). Returns the assembled context
    (chunks in document order) and the per-chunk scores.
    """
    n_queries, n_chunks = sim_matrix.shape
    best = np.max(sim_matrix, axis=0)

    # Candidate pool: union of each query's top-k (noise filter).
    candidates: set[int] = set()
    for q in range(n_queries):
        top = np.argsort(-sim_matrix[q])[:top_k]
        candidates.update(int(i) for i in top)

    # Phase 1: each query's single best candidate.
    first: list[int] = []
    if queries is None:
        for q in range(n_queries):
            for idx in np.argsort(-sim_matrix[q]):
                idx = int(idx)
                if idx in candidates:
                    first.append(idx)
                    break
    else:
        # Pillar-fair reservation: each pillar draws from its own budget share
        # (PILLAR_WEIGHTS), so later pillars keep a guaranteed slice.
        from app.services.kpi_registry import PILLAR_WEIGHTS

        share = {p: budget_chars * PILLAR_WEIGHTS[p] for p in PILLAR_WEIGHTS}
        used = {p: 0.0 for p in PILLAR_WEIGHTS}
        reserved: set[int] = set()
        for _key, pillar, q in queries:
            for idx in np.argsort(-sim_matrix[q]):
                idx = int(idx)
                if idx in candidates and idx not in reserved:
                    size = len(chunk_texts[idx])
                    if used[pillar] + size > share[pillar]:
                        break  # this pillar's share is spent
                    reserved.add(idx)
                    used[pillar] += size
                    first.append(idx)
                    break

    # Dedup preserving: phase-1 order (KPI coverage) before global relevance.
    seen: set[int] = set()
    ordered: list[int] = []
    for idx in first + sorted(candidates, key=lambda i: -best[i]):
        if idx not in seen:
            seen.add(idx)
            ordered.append(idx)

    chosen: list[int] = []
    used = 0
    for idx in ordered:
        size = len(chunk_texts[idx])
        if used + size > budget_chars:
            continue
        chosen.append(idx)
        used += size
        if used >= budget_chars:
            break
    if not chosen:
        # Budget too small even for one candidate: take the single best chunk.
        chosen = [ordered[0]]

    chosen.sort()
    scores = {idx: round(float(best[idx]), 6) for idx in chosen}
    ctx = f"\n\n{SECTION_MARKER}\n\n".join(chunk_texts[i] for i in chosen)
    return ctx, scores


def sweep_context(
    text: str,
    budget_chars: int = RAG_CONTEXT_BUDGET_CHARS,
) -> str:
    """Fallback context with even coverage of the whole document.

    Used when retrieval comes back too empty: takes evenly spaced chunks across
    the document (always including the head) so no section can be starved.
    """
    chunks = split_text(text)
    total = sum(len(c) for c in chunks)
    if total <= budget_chars:
        return "\n\n".join(chunks)

    # Fill the budget with evenly spaced ~1k-char chunks, not a token-starved
    # handful: 4000-char spacing left 90%+ of a real 274k-char report unseen.
    n_target = max(2, budget_chars // CHUNK_CHARS)
    indices = sorted(
        {int(round(i * (len(chunks) - 1) / max(1, n_target - 1))) for i in range(n_target)}
    )
    chosen: list[int] = []
    used = 0
    for idx in indices:
        size = len(chunks[idx])
        if used + size > budget_chars:
            continue
        chosen.append(idx)
        used += size
    chosen.sort()
    return "\n\n".join(chunks[i] for i in chosen)


def merge_extractions(*metric_dicts: dict) -> dict:
    """Merge per-pass extractions: first non-zero value wins per KPI (0 = absent)."""
    if not metric_dicts:
        return {}
    merged: dict = {}
    for key in metric_dicts[0]:
        for d in metric_dicts:
            value = d.get(key) or 0
            if value:
                merged[key] = float(value)
                break
        else:
            merged[key] = 0.0
    return merged


# --------------------------------------------------------------------------
# Orchestration (model-dependent)
# --------------------------------------------------------------------------
def build_rag_context(text: str) -> str:
    """Full retrieval pipeline: chunk → embed → query → assemble context."""
    chunks = split_text(text)
    chunk_embeddings = embed_texts(chunks)
    queries = kpi_queries()
    query_embeddings = embed_texts(list(queries.values()))

    from app.services.kpi_registry import KPIS as _KPIS

    pillar_of = {k["key"]: k["pillar"] for k in _KPIS}
    query_meta = [(key, pillar_of[key], q) for q, key in enumerate(queries)]

    sim = score_chunks(query_embeddings, chunk_embeddings)
    context, _scores = select_chunks(sim, chunks, queries=query_meta)
    return context