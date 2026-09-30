# KPI Extraction Pipeline (Phase 2)

How the backend turns report text into the 39 registry KPIs — and how large
documents are handled without blowing the free-tier LLM token budget.

## The problem

Real ESG reports are 50–120 dense pages. Feeding a whole report to one LLM
request exceeds the token budget, and simple truncation (`text[:15000]`) just
discards the pages that hold most KPI values. (Demonstrated live: a 77-page
Infosys report stalled Groq's free tier with `Requested 59933, Limit 8000`, and
truncation reduced it to 5–6 extracted KPIs.)

Report-specific windowing heuristics were tried and **removed** — they don't
generalise to other companies' formats.

## The strategy: size-based dispatch

`backend/app/api/reports.py` → `extract_report_metrics(text)` picks a strategy:

| Document size | Strategy | LLM requests |
|---|---|---|
| ≤ `SINGLE_PASS_CHARS` (18,000 chars) | `single_pass` — whole text, one structured-output call (original behaviour) | 1 |
| larger | `rag` — retrieve the KPI-relevant sections, extract from that context | 1 |
| larger + retrieval too sparse (< 6 non-zero KPIs) | `rag+fallback` — RAG merge with a full-document coverage sweep | 2 (paced) |

The response of `POST /report` includes `extraction_mode` (`single_pass` |
`rag` | `rag+fallback`) so extractors and auditors can see provenance.

Every request is capped well under the free-tier **8k tokens/minute** budget:
the RAG context is ≤ ~18k chars (≈4.5k input tokens) plus prompt + output.

## RAG service — `backend/app/services/rag.py`

Generic, report-agnostic retrieval across four steps:

```
                       ┌─────────────────────────────────────────────┐
  document ─► 1. chunk │ split into ~1,000-char line-aligned pieces  │
                       │              (150-char overlap)             │
                       ├─────────────────────────────────────────────┤
                       │ 2. embed   fastembed + BAAI/bge-small-en-   │
                       │             v1.5 (384-dim, local, no key)   │
                       ├─────────────────────────────────────────────┤
                       │ 3. retrieve one query per KPI built from the│
                       │             registry (label + unit + desc)  │
                       ├─────────────────────────────────────────────┤
                       │ 4. assemble top chunks (top-4 per query,    │
                       │             dedup, cap ~18k chars), joined  │
                       └───────────────┬─────────────────────────────┘
                                       ▼
                          extract_esg_metrics(context)  (unchanged LLM call)
```

### 1. Chunking — `split_text()`

- Splits on **line boundaries** (tables stay intact per chunk) rather than raw
  character windows.
- Target ~1,000 chars per chunk (~250 tokens) with a **150-char overlap** so
  context straddling a cut survives.
- Very long single-line paragraphs are hard-wrapped at the chunk size.
- Pure function — unit-tested without the model.

### 2. Embeddings — `embed_texts()`

- **fastembed** + `BAAI/bge-small-en-v1.5`: lightweight ONNX runtime, no GPU,
  no API key, ~130MB one-time download (warmed at backend startup via the
  FastAPI lifespan — see `backend/app/main.py`).
- Imported lazily inside `embedding_model()` so the app (and offline tests)
  work even before fastembed is installed.

### 3. Retrieval — `kpi_queries()` + `select_chunks()`

- Each of the 39 KPIs contributes one search query, built from the KPI registry
  itself (`label (unit): description`) — no hand-written query bank, and new
  KPIs automatically get a query when added to the registry.
- Cosine similarity is computed locally in numpy (`score_chunks`).
- A chunk is considered **only if it ranks in the top-4 for at least one KPI
  query**, then ranked by its best score across all queries, deduplicated, and
  greedily added to the context until the character budget is consumed.

### 4. Fallback — `sweep_context()` + `merge_extractions()`

If the RAG pass comes back with fewer than `MIN_NONZERO_KPIS` (6) non-zero
KPIs, a **coverage sweep** runs: evenly spaced chunks across the *whole*
document (head always included) are extracted in a second LLM pass — the two
passes are merged with **first non-zero value wins** per KPI (RAG preferred,
sweep fills the gaps). The second call is paced (40s) to respect the token
budget. If retrieval or the sweep itself throws, the pipeline degrades to the
safest available result instead of failing the upload.

## Tunables (constants at the top of `rag.py`)

| Constant | Default | Meaning |
|---|---|---|
| `CHUNK_CHARS` | 1000 | chunk target size |
| `CHUNK_OVERLAP` | 150 | overlap carried across cuts |
| `TOP_K_PER_QUERY` | 4 | chunks per KPI query before dedup |
| `RAG_CONTEXT_BUDGET_CHARS` | 18,000 | hard cap on LLM input context |
| `SINGLE_PASS_CHARS` | 18,000 | below this, skip RAG (fast path) |
| `MIN_NONZERO_KPIS` | 6 | below this, trigger the fallback sweep |
| `EMBED_MODEL_NAME` | BAAI/bge-small-en-v1.5 | local embedding model |

## Why this is report-agnostic

- No company names, page numbers or layout assumptions anywhere (the Infosys-
  specific windows were deleted).
- Queries come from the registry; context assembly + merge are deterministic;
  the LLM prompt is byte-for-byte the same single-pass prompt, just fed a
  retrieved context instead of the whole document.

## Known limitations / next steps

- **Scanned/image PDFs** extract no text (PyMuPDF text-only) — OCR is a separate
  future feature.
- Chunks are embedded **in memory per upload** — persistence (e.g. `pgvector`
  in Postgres) for reuse/audit/comparison is a planned extension; the chunking
  and embedding code is unchanged by that work.
- Multi-pass per-pillar extraction is possible if single-pass RAG quality ever
  needs raising (the architecture already isolates queries and merge).