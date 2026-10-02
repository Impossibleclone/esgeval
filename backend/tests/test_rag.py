"""Pure unit tests for the RAG service — no embedding model, no network.

fastembed is imported lazily inside rag.py, so these tests run anywhere the
backend package imports (numpy only).
"""

import numpy as np

from app.services import rag


# --- split_text -----------------------------------------------------------
def test_split_text_sizes_and_overlap():
    text = "\n".join(
        f"line {i}: the quick brown fox jumps over the lazy dog " * 2
        for i in range(500)
    )
    chunks = rag.split_text(text)
    assert len(chunks) > 10
    for chunk in chunks:
        # Lines can exceed the budget only by the overlap tail carried over.
        assert len(chunk) <= rag.CHUNK_CHARS + rag.CHUNK_OVERLAP + 1
    # Every line survives somewhere (overlap may duplicate, never drop).
    joined = " ".join(chunks)
    assert "line 0:" in joined
    assert "line 499:" in joined


def test_split_text_wraps_long_lines():
    long = "x" * 5000 + "\ny"
    chunks = rag.split_text(long, chunk_chars=1000, overlap=0)
    assert all(len(c) <= 1000 for c in chunks)
    # Newlines act as separators; every character of the source survives.
    assert "".join(chunks) == long.replace("\n", "")
    assert any("y" in c for c in chunks)


def test_split_text_small_document_is_single_chunk():
    assert rag.split_text("hello world\nsecond line") == [
        "hello world\nsecond line",
    ]


def test_split_text_drops_blank_only_lines():
    text = "\n\n\nonly content here\n\n"
    assert rag.split_text(text) == ["only content here"]


# --- select_chunks --------------------------------------------------------
def test_select_chunks_picks_top_results_and_respects_budget():
    # ~110 chars each; budget 300 fits exactly two chunks.
    chunks = [f"chunk {i}: " + "data " * 20 for i in range(8)]
    sim = np.zeros((2, 8), dtype=np.float32)
    sim[0, 3] = 0.99      # query 1 strongly prefers chunk 3
    sim[1, 6] = 0.95      # query 2 strongly prefers chunk 6
    sim[0, 0] = 0.5       # chunk 0 is only mildly relevant

    ctx, scores = rag.select_chunks(sim, chunks, budget_chars=300)
    assert "chunk 3" in ctx and "chunk 6" in ctx
    assert "chunk 0" not in ctx                 # outbid by budget
    assert ctx.index("chunk 3") < ctx.index("chunk 6")  # document order
    assert scores == {3: 0.99, 6: 0.95}


def test_select_chunks_ignores_not_top_k():
    chunks = [f"chunk {i}" for i in range(4)]
    sim = np.zeros((3, 4), dtype=np.float32)
    # Chunk 3 is 2nd-best for query 0 and not top-k for any other query.
    sim[0, 1] = 0.9
    sim[0, 3] = 0.87
    sim[0, 2] = 0.1
    ctx, _ = rag.select_chunks(sim, chunks, top_k=2, budget_chars=10_000)
    assert "chunk 2" not in ctx   # never in any query's top-2


def test_select_chunks_single_best_when_budget_tiny():
    chunks = [f"chunk {i}: " + "words " * 50 for i in range(4)]  # ~260 chars
    sim = np.zeros((1, 4), dtype=np.float32)
    sim[0, 2] = 0.9
    ctx, _ = rag.select_chunks(sim, chunks, budget_chars=50)
    assert ctx == chunks[2]  # only one chunk fits


def test_select_chunks_guarantees_per_query_coverage():
    # chunk 2 is the best chunk for queries 0 and 1 (0.6); chunk 4 is the best
    # for query 2 alone (0.4) but ranks *below* the generic chunk 0 (0.5)
    # globally — under pure relevance ranking chunk 4 would lose the budget,
    # but the per-query coverage guarantee must keep it.
    chunks = [f"chunk {i}: " + "data " * 19 for i in range(5)]  # ~104 chars each
    sim = np.zeros((3, 5), dtype=np.float32)
    sim[0, 2] = 0.6
    sim[0, 0] = 0.5
    sim[0, 4] = 0.2
    sim[1, 2] = 0.6
    sim[2, 4] = 0.4

    ctx, _ = rag.select_chunks(sim, chunks, top_k=4, budget_chars=250)
    # a 250-char budget fits exactly two 104-char chunks: the per-query pair
    # (2 and 4) must beat the relevance pair (2 and 0)
    assert "chunk 2" in ctx and "chunk 4" in ctx
    assert "chunk 0" not in ctx


def test_select_chunks_pillar_fair_reservation_reaches_last_pillar():
    # 6 queries (E×2, S×2, G×2), each query best-matches its own chunk.
    # With a 4-chunk budget the legacy registry-order phase-1 (E→S→G) fills
    # E0,E1,S0,S1 and G never gets a chunk. Pillar-fair reservation splits the
    # budget via registry weights, so G keeps a guaranteed slice.
    chunks = [f"chunk {i}: " + "data " * 19 for i in range(6)]  # ~103 chars each
    sim = np.eye(6, dtype=np.float32)
    queries = [("e0", "E", 0), ("e1", "E", 1), ("s0", "S", 2),
               ("s1", "S", 3), ("g0", "G", 4), ("g1", "G", 5)]

    legacy, _ = rag.select_chunks(sim, chunks, top_k=4, budget_chars=416)
    assert "chunk 4" not in legacy and "chunk 5" not in legacy  # G starved

    fair, _ = rag.select_chunks(sim, chunks, top_k=4, budget_chars=416, queries=queries)
    assert "chunk 4" in fair  # G's share made it into the context


# --- sweep_context --------------------------------------------------------
def test_sweep_context_within_budget_and_covers_whole_doc():
    text = "\n".join(f"section {i}: " + "text " * 120 for i in range(200))
    total = len(text)
    assert total > rag.SINGLE_PASS_CHARS  # genuinely a large document
    ctx = rag.sweep_context(text, budget_chars=rag.RAG_CONTEXT_BUDGET_CHARS)
    assert len(ctx) <= rag.RAG_CONTEXT_BUDGET_CHARS + 40
    assert "section 0" in ctx     # head always included
    assert "section 199" in ctx   # tail reachable too


def test_sweep_context_spreads_selection_not_a_handful():
    # The old 4000-char spacing selected only ~4 chunks on a large document,
    # leaving 90%+ of a real report unseen by the fallback. Selection must be
    # much denser so the sweep actually covers the document.
    text = "\n".join(f"section {i}: " + "text " * 120 for i in range(200))
    ctx = rag.sweep_context(text, budget_chars=rag.RAG_CONTEXT_BUDGET_CHARS)
    hits = sum(1 for i in range(200) if f"section {i}" in ctx)
    assert hits >= 12  # was 4 with the old token-starved spacing


def test_sweep_context_skips_when_small():
    small = "a deliberately short document"
    assert rag.sweep_context(small) == small


# --- merge_extractions ----------------------------------------------------
def test_merge_first_nonzero_wins():
    a = {"k1": 10.0, "k2": 0.0, "k3": 5.0}
    b = {"k1": 99.0, "k2": 7.0, "k3": 0.0}
    merged = rag.merge_extractions(a, b)
    assert merged == {"k1": 10.0, "k2": 7.0, "k3": 5.0}


def test_merge_all_zero_stays_zero():
    assert rag.merge_extractions({"a": 0.0}, {"a": 0.0}) == {"a": 0.0}


# --- kpi_queries ----------------------------------------------------------
def test_kpi_queries_cover_all_39_kpis():
    queries = rag.kpi_queries()
    assert len(queries) == 39
    assert "ghg_emissions_total" in queries
    assert "tCO₂e" in queries["ghg_emissions_total"]