"""Unit tests for the extraction *dispatch* logic in app.api.reports.

extract_report_metrics picks the strategy by document size (single-pass vs RAG
vs RAG+fallback). The model/LLM/network parts are monkeypatched so these tests
run offline — the branching itself is what we're testing.
"""

import pytest

from app.api import reports
from app.services import rag


@staticmethod
def _rich_metrics() -> dict:
    """39 keys, 10 non-zero — enough to satisfy MIN_NONZERO_KPIS."""
    return {f"k{i}": float(i) for i in range(1, 40)} | {f"z{i}": 0.0 for i in range(5)}


@staticmethod
def _sparse_metrics() -> dict:
    """Only one non-zero KPI — triggers the fallback sweep."""
    return {"k1": 5.0, "k2": 0.0, "k3": 0.0}


def test_small_document_uses_single_pass(monkeypatch):
    calls = []
    monkeypatch.setattr(
        reports, "extract_esg_metrics",
        lambda text: calls.append(text) or _rich_metrics(),
    )
    monkeypatch.setattr(reports.rag, "build_rag_context", lambda t: "RAG")  # must NOT run

    metrics, mode = reports.extract_report_metrics("small report text")

    assert mode == "single_pass"
    assert calls == ["small report text"]  # whole text, no truncation


def test_large_document_uses_rag(monkeypatch):
    text = "x" * (rag.SINGLE_PASS_CHARS + 100)
    calls = []
    monkeypatch.setattr(reports, "extract_esg_metrics", lambda t: calls.append(t) or _rich_metrics())
    monkeypatch.setattr(reports.rag, "build_rag_context", lambda t: "@RAG@context")
    monkeypatch.setattr(reports.rag, "sweep_context", lambda t: "SWEEP")  # must NOT run

    metrics, mode = reports.extract_report_metrics(text)

    assert mode == "rag"
    assert calls == ["@RAG@context"]
    assert metrics == _rich_metrics()  # RAG result kept, no sweep


def test_sparse_rag_merges_with_sweep(monkeypatch):
    text = "x" * (rag.SINGLE_PASS_CHARS + 100)
    calls = []
    monkeypatch.setattr(
        reports, "extract_esg_metrics",
        lambda t: calls.append(t) or (_sparse_metrics() if "@RAG@" in t else _rich_metrics()),
    )
    monkeypatch.setattr(reports.rag, "build_rag_context", lambda t: "@RAG@context")
    monkeypatch.setattr(reports.rag, "sweep_context", lambda t: "@SWEEP@")
    monkeypatch.setattr(reports.time, "sleep", lambda s: None)  # don't actually pace

    metrics, mode = reports.extract_report_metrics(text)

    assert mode == "rag+fallback"
    assert calls == ["@RAG@context", "@SWEEP@"]  # RAG pass then paced sweep pass
    # merge: first non-zero wins → k1 from the sparse RAG result, rest from sweep
    assert metrics["k1"] == 5.0
    assert metrics["k2"] == 2.0


def test_rag_failure_degrades_to_sweep(monkeypatch):
    text = "x" * (rag.SINGLE_PASS_CHARS + 100)
    calls = []
    monkeypatch.setattr(reports, "extract_esg_metrics", lambda t: calls.append(t) or _rich_metrics())
    monkeypatch.setattr(reports.rag, "build_rag_context", lambda t: (_ for _ in ()).throw(RuntimeError("no model")))
    monkeypatch.setattr(reports.rag, "sweep_context", lambda t: "@SWEEP@")

    metrics, mode = reports.extract_report_metrics(text)

    assert mode == "rag+fallback"
    assert calls == ["@SWEEP@"]  # degraded to the coverage sweep only


def test_sweep_failure_keeps_rag_result(monkeypatch):
    text = "x" * (rag.SINGLE_PASS_CHARS + 100)
    monkeypatch.setattr(reports, "extract_esg_metrics", lambda t: _sparse_metrics())
    monkeypatch.setattr(reports.rag, "build_rag_context", lambda t: "@RAG@context")
    monkeypatch.setattr(
        reports.rag, "sweep_context",
        lambda t: (_ for _ in ()).throw(RuntimeError("scan error")),
    )
    monkeypatch.setattr(reports.time, "sleep", lambda s: None)

    metrics, mode = reports.extract_report_metrics(text)

    assert mode == "rag"
    assert metrics == _sparse_metrics()  # RAG result preserved on sweep failure