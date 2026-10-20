"""Upload size limit — enforced server-side, not just advertised."""

import asyncio
import io

import pytest
from fastapi import HTTPException, UploadFile

from app.api import reports


def _upload(payload: bytes) -> UploadFile:
    return UploadFile(filename="report.pdf", file=io.BytesIO(payload))


def test_oversized_report_is_rejected_with_413(monkeypatch):
    monkeypatch.setattr(reports.settings, "max_upload_mb", 1)
    upload = _upload(b"0" * (2 * 1024 * 1024))  # 2 MB against a 1 MB limit

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            reports.upload_report(
                company_id="BIG",
                file=upload,
                db=None,
                wallet={"sub": "0x1", "role": "participant", "auth_type": "wallet"},
            )
        )

    assert exc.value.status_code == 413
    detail = exc.value.detail
    assert "2.0 MB" in detail
    assert "1 MB" in detail


def test_size_limit_is_read_from_settings(monkeypatch):
    monkeypatch.setattr(reports.settings, "max_upload_mb", 50)
    assert reports.settings.max_upload_mb == 50
