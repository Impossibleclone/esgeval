"""IPFS pin health: is a document still retrievable, and can it be restored?

A pin can be dropped (deleted in the provider's dashboard, or expired by a
policy) while the verdict pointing at it stays on-chain. Because a CID is the
hash of the content, re-pinning the same bytes returns the same CID — so the
on-chain pointer survives. These tests cover that contract.
"""

import pytest

from app.services import ipfs


class FakeResponse:
    def __init__(self, status_code=200, content=b"", headers=None):
        self.status_code = status_code
        self.content = content
        self.headers = headers or {}


def test_pin_status_reports_a_resolvable_document(monkeypatch):
    monkeypatch.setattr(
        ipfs.requests,
        "head",
        lambda *a, **k: FakeResponse(200, headers={"Content-Length": "16113"}),
    )
    status = ipfs.pin_status("QmSomething")
    assert status["resolvable"] is True
    assert status["size"] == 16113
    assert status["gateway_url"].endswith("/QmSomething")


def test_pin_status_reports_a_missing_document(monkeypatch):
    monkeypatch.setattr(ipfs.requests, "head", lambda *a, **k: FakeResponse(404))
    assert ipfs.pin_status("QmGone")["resolvable"] is False


def test_pin_status_survives_a_gateway_error(monkeypatch):
    def boom(*a, **k):
        raise ipfs.requests.RequestException("no route to host")

    monkeypatch.setattr(ipfs.requests, "head", boom)
    assert ipfs.pin_status("QmAnything")["resolvable"] is False


def test_repin_restores_the_same_cid(monkeypatch):
    monkeypatch.setattr(ipfs.requests, "get", lambda *a, **k: FakeResponse(200, b"%PDF-1.7 body"))
    monkeypatch.setattr(ipfs, "pin_to_pinata", lambda data, name: "QmOriginal")

    result = ipfs.repin("QmOriginal")
    assert result["restored"] is True
    assert result["cid"] == "QmOriginal"
    assert result["size"] == len(b"%PDF-1.7 body")


def test_repin_reports_a_changed_cid(monkeypatch):
    monkeypatch.setattr(ipfs.requests, "get", lambda *a, **k: FakeResponse(200, b"different"))
    monkeypatch.setattr(ipfs, "pin_to_pinata", lambda data, name: "QmSomethingElse")

    result = ipfs.repin("QmOriginal")
    assert result["restored"] is False
    assert "different CID" in result["reason"]


def test_repin_fails_when_the_content_is_gone(monkeypatch):
    monkeypatch.setattr(ipfs.requests, "get", lambda *a, **k: FakeResponse(404))
    result = ipfs.repin("QmGone")
    assert result["restored"] is False
    assert "no longer retrievable" in result["reason"]


def test_ensure_pinned_does_nothing_when_the_pin_is_alive(monkeypatch):
    monkeypatch.setattr(
        ipfs.requests, "head", lambda *a, **k: FakeResponse(200, headers={"Content-Length": "10"})
    )
    result = ipfs.ensure_pinned("QmAlive")
    assert result["resolvable"] is True
    assert result["restored"] is False


def test_ensure_pinned_restores_a_dropped_pin(monkeypatch):
    monkeypatch.setattr(ipfs.requests, "head", lambda *a, **k: FakeResponse(404))
    monkeypatch.setattr(ipfs.requests, "get", lambda *a, **k: FakeResponse(200, b"body"))
    monkeypatch.setattr(ipfs, "pin_to_pinata", lambda data, name: "QmDropped")

    result = ipfs.ensure_pinned("QmDropped")
    assert result["restored"] is True
    assert result["cid"] == "QmDropped"


def test_ensure_pinned_reports_an_unrecoverable_pin(monkeypatch):
    monkeypatch.setattr(ipfs.requests, "head", lambda *a, **k: FakeResponse(404))
    monkeypatch.setattr(ipfs.requests, "get", lambda *a, **k: FakeResponse(404))

    result = ipfs.ensure_pinned("QmGone")
    assert result["resolvable"] is False
    assert result["restored"] is False
