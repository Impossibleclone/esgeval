"""Phase 3 — regulator receipt and independent verification.

Two outputs, both built from data a third party can check:

* a **receipt** — a stable JSON document with the verdict, full score
  breakdown, per-KPI evidence, signed message and a SHA-256 digest;
* a **verification bundle** — a set of explicit checks that compare the
  database row, the IPFS-pinned manifest and the on-chain record.

The checks distinguish a *failed* check (the evidence disagrees) from an
*unavailable* one (the gateway/RPC could not be reached). An outage must never
be presented as tampering, and an old record without evidence must never be
back-filled with invented citations.
"""

import hashlib
import json

from app.config import settings
from app.services.audit_workflow import MANIFEST_SCHEMA_VERSION
from app.services.blockchain import (
    build_audit_message_from_values,
    read_onchain_verdict,
    recover_message_signer,
)
from app.services.evidence import evidence_is_captured
from app.services.ipfs import fetch_json_from_gateway

RECEIPT_VERSION = 1
CHAIN_NAME = "Polygon Amoy"
CHAIN_ID = 80002
CHAIN_EXPLORER = "https://amoy.polygonscan.com"


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _digest(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _evidence_for(report) -> dict:
    if report.evidence:
        return report.evidence
    return {
        "schema_version": 0,
        "captured": False,
        "reason": "Evidence was not captured when this report was ingested (it predates the evidence workflow).",
        "kpis": {},
        "unmatched": [],
    }


def _manifest_schema_for(report) -> int | None:
    if not report.verdict_cid:
        return None
    # v1 manifests have no evidence field at all. Evidence is present on every
    # report ingested after the workflow existed — including form submissions,
    # whose marker says there is no source PDF to quote.
    return 2 if report.evidence is not None else 1


def build_receipt(report) -> dict:
    """A downloadable, printable record of one verified verdict."""
    evidence = _evidence_for(report)
    captured = evidence_is_captured(evidence)
    message = build_audit_message_from_values(
        report.id,
        report.company_id,
        report.provisional_score,
        report.cid,
        report.verdict_cid,
    )

    limitations = [
        "Polygon Amoy is a public testnet. The transaction proves the mechanism; it is not a regulatory filing.",
        "The auditor's EIP-191 signature commits to the verdict manifest CID. The score and document are attested on-chain; the full reasoning is retrievable from IPFS.",
        "Per-KPI evidence is a deterministic page/quote locator captured at ingestion. It shows where a value was found, not an LLM's internal reasoning.",
        "reporting_period is submitter-supplied free text, and company_id is not yet bound to a legal entity or wallet identity.",
    ]
    if not captured:
        if report.source == "form":
            limitations.append(
                "This is a structured form submission; there is no source PDF to quote."
            )
        elif report.evidence:
            limitations.append(
                "Per-KPI evidence could not be captured: "
                + (evidence.get("reason") or "the source PDF yielded no usable text.")
            )
        else:
            limitations.append(
                "This report predates per-KPI evidence capture. It is marked as not captured rather than reconstructed."
            )

    payload = {
        "receipt_version": RECEIPT_VERSION,
        "kind": "esg_regulator_receipt",
        "report": {
            "id": report.id,
            "company_id": report.company_id,
            "reporting_period": report.reporting_period,
            "source": report.source,
            "submitted_by": report.submitted_by,
            "submitted_at": _iso(report.timestamp),
            "status": report.status,
        },
        "verdict": {
            "score": report.provisional_score,
            "verified_at": _iso(report.reviewed_at),
            "auditor_address": report.auditor_address,
            "signature": report.auditor_signature,
            "verdict_cid": report.verdict_cid,
            "manifest_schema_version": _manifest_schema_for(report),
            "onchain": bool(report.tx_hash),
            "tx_hash": report.tx_hash,
            "contract_address": report.contract_address,
        },
        "document": {
            "cid": report.cid,
            "gateway_path": f"/ipfs/{report.cid}" if report.cid else None,
        },
        "extraction": {
            "mode": report.extraction_mode,
            "model": settings.groq_model,
            "evidence_method": evidence.get("method"),
        },
        "score_breakdown": report.score_breakdown,
        "metrics": report.metrics or {},
        "original_metrics": report.original_metrics,
        "corrections": report.corrections or [],
        "audit_note": report.audit_note,
        "evidence": evidence,
        "signed_message": message,
        "chain": {
            "name": CHAIN_NAME,
            "chain_id": CHAIN_ID,
            "explorer": CHAIN_EXPLORER,
            "contract_address": report.contract_address or settings.contract_address or None,
            "tx_url": f"{CHAIN_EXPLORER}/tx/{report.tx_hash}" if report.tx_hash else None,
        },
        "verification": {
            "manifest_schema_expected": MANIFEST_SCHEMA_VERSION,
            "manifest_url": f"/ipfs/{report.verdict_cid}" if report.verdict_cid else None,
            "steps": [
                "Fetch the verdict manifest from IPFS using verdict_cid.",
                "Rebuild the signed message exactly as shown in signed_message.",
                "Recover the signer with EIP-191 personal_sign and compare it with auditor_address.",
                "Compare the manifest score, document CID and company with the on-chain record.",
                "Where evidence was captured, check each KPI's page/quote against the source PDF on IPFS.",
            ],
        },
        "limitations": limitations,
    }
    payload["receipt_digest"] = {
        "algorithm": "sha256",
        "scope": "canonical JSON of every field except receipt_digest (sorted keys, compact separators)",
        "value": _digest(payload),
    }
    return payload


def _check(check_id: str, label: str, status: str, detail: str) -> dict:
    return {"id": check_id, "label": label, "status": status, "detail": detail}


def _manifest_snapshot(manifest: dict | None) -> dict | None:
    if not manifest:
        return None
    report = manifest.get("report") or {}
    document = manifest.get("document") or {}
    evidence = manifest.get("evidence") or {}
    return {
        "schema_version": manifest.get("schema_version"),
        "kind": manifest.get("kind"),
        "report_id": report.get("id"),
        "company_id": report.get("company_id"),
        "reporting_period": report.get("reporting_period"),
        "document_cid": document.get("cid"),
        "score": manifest.get("score"),
        "evidence_captured": bool(evidence.get("captured")),
        "evidence_kpis": evidence.get("kpis_with_evidence") if evidence.get("captured") else None,
        "evidence_extracted_kpis": evidence.get("extracted_kpis") if evidence.get("captured") else None,
    }


def verify_report(report) -> dict:
    """Check the database row, IPFS manifest and chain record against each other."""
    checks: list[dict] = []

    checks.append(
        _check(
            "database_status",
            "Report is marked verified",
            "pass" if report.status == "VERIFIED" else "fail",
            f"Current database status: {report.status}.",
        )
    )

    manifest = fetch_json_from_gateway(report.verdict_cid) if report.verdict_cid else None
    if not report.verdict_cid:
        checks.append(
            _check(
                "manifest_available",
                "Verdict manifest is pinned",
                "warn",
                "No verdict CID is recorded for this report; it predates the signed-manifest workflow.",
            )
        )
    elif manifest is None:
        checks.append(
            _check(
                "manifest_available",
                "Verdict manifest is pinned",
                "warn",
                "The manifest could not be fetched from the gateway. This is an availability problem, not proof that the verdict is invalid.",
            )
        )
    else:
        checks.append(
            _check(
                "manifest_available",
                "Verdict manifest is pinned",
                "pass",
                f"Manifest {report.verdict_cid} fetched from IPFS.",
            )
        )

    if manifest is not None:
        report_block = manifest.get("report") or {}
        document = manifest.get("document") or {}
        expected = {
            "kind": "esg_verdict",
            "report_id": report.id,
            "company_id": report.company_id,
            "document_cid": report.cid,
            "score": report.provisional_score,
        }
        actual = {
            "kind": manifest.get("kind"),
            "report_id": report_block.get("id"),
            "company_id": report_block.get("company_id"),
            "document_cid": document.get("cid"),
            "score": manifest.get("score"),
        }
        mismatches = [
            f"{key}: manifest={actual[key]!r}, report={expected[key]!r}"
            for key in expected
            if actual[key] != expected[key]
        ]
        checks.append(
            _check(
                "manifest_content",
                "Manifest matches the verified report",
                "fail" if mismatches else "pass",
                "; ".join(mismatches) if mismatches else "Company, document CID and score agree.",
            )
        )

        manifest_metrics = manifest.get("metrics")
        checks.append(
            _check(
                "manifest_metrics",
                "Manifest metrics match the report",
                "pass" if manifest_metrics == (report.metrics or {}) else "fail",
                "The pinned metrics are identical to the stored metrics."
                if manifest_metrics == (report.metrics or {})
                else "The pinned metrics differ from the stored metrics.",
            )
        )

        evidence = manifest.get("evidence") or {}
        if evidence.get("captured"):
            checks.append(
                _check(
                    "manifest_evidence",
                    "Per-KPI evidence is in the manifest",
                    "pass",
                    f"{evidence.get('kpis_with_evidence', 0)} of "
                    f"{evidence.get('extracted_kpis', 0)} non-zero KPIs have a page/quote.",
                )
            )
        else:
            checks.append(
                _check(
                    "manifest_evidence",
                    "Per-KPI evidence is in the manifest",
                    "warn",
                    evidence.get("reason")
                    or "This manifest predates evidence capture; it is marked as not captured.",
                )
            )

    # Signature: when a manifest exists, rebuild the message from the manifest
    # values so a tampered manifest cannot hide behind a valid database row.
    if manifest is not None:
        report_block = manifest.get("report") or {}
        document = manifest.get("document") or {}
        message = build_audit_message_from_values(
            report_block.get("id"),
            report_block.get("company_id"),
            manifest.get("score"),
            document.get("cid"),
            report.verdict_cid,
        )
    else:
        message = build_audit_message_from_values(
            report.id,
            report.company_id,
            report.provisional_score,
            report.cid,
            report.verdict_cid,
        )

    recovered = recover_message_signer(message, report.auditor_signature) if report.auditor_signature else None
    if not report.auditor_signature:
        checks.append(
            _check(
                "signature",
                "Auditor signature recovers to the recorded auditor",
                "warn",
                "No auditor signature is stored for this report.",
            )
        )
    elif recovered is None:
        checks.append(
            _check(
                "signature",
                "Auditor signature recovers to the recorded auditor",
                "fail",
                "The stored signature could not be recovered.",
            )
        )
    else:
        matches = recovered.lower() == (report.auditor_address or "").lower()
        checks.append(
            _check(
                "signature",
                "Auditor signature recovers to the recorded auditor",
                "pass" if matches else "fail",
                f"Recovered {recovered}; recorded auditor {report.auditor_address}.",
            )
        )

    # Chain: compare the contract's own record, not just the transaction hash.
    if not report.tx_hash:
        checks.append(
            _check(
                "onchain_record",
                "On-chain record matches the database",
                "warn",
                "No transaction hash is stored; this verdict was not anchored on-chain.",
            )
        )
    else:
        chain = read_onchain_verdict(report.company_id, report.cid)
        if not chain["available"]:
            checks.append(
                _check(
                    "onchain_record",
                    "On-chain record matches the database",
                    "warn",
                    f"Chain read unavailable: {chain.get('reason') or 'RPC unreachable'}. The transaction itself can still be checked on the explorer.",
                )
            )
        elif not chain["found"]:
            checks.append(
                _check(
                    "onchain_record",
                    "On-chain record matches the database",
                    "fail",
                    "The contract was reachable but has no record for this document CID.",
                )
            )
        else:
            record = chain["record"]
            problems = []
            if record.get("provisional_score") != report.provisional_score:
                problems.append("score differs")
            if (record.get("cid") or "") != (report.cid or ""):
                problems.append("document CID differs")
            if (record.get("auditor_address") or "").lower() != (report.auditor_address or "").lower():
                problems.append("auditor differs")
            checks.append(
                _check(
                    "onchain_record",
                    "On-chain record matches the database",
                    "fail" if problems else "pass",
                    ", ".join(problems)
                    if problems
                    else "Contract score, CID and auditor agree with the database.",
                )
            )

            if record.get("signature"):
                chain_message = build_audit_message_from_values(
                    (manifest or {}).get("report", {}).get("id", report.id),
                    record.get("company_id"),
                    record.get("provisional_score"),
                    record.get("cid"),
                    report.verdict_cid,
                )
                chain_signer = recover_message_signer(chain_message, record["signature"])
                chain_matches = bool(
                    chain_signer
                    and chain_signer.lower() == (record.get("auditor_address") or "").lower()
                )
                checks.append(
                    _check(
                        "onchain_signature",
                        "On-chain signature recovers to the on-chain auditor",
                        "pass" if chain_matches else "fail",
                        f"Recovered {chain_signer or 'nothing'}; on-chain auditor {record.get('auditor_address')}.",
                    )
                )
            else:
                checks.append(
                    _check(
                        "onchain_signature",
                        "On-chain signature recovers to the on-chain auditor",
                        "warn",
                        "The contract record does not expose an auditor signature, so only the stored signature could be checked.",
                    )
                )

    failures = [check for check in checks if check["status"] == "fail"]
    warnings = [check for check in checks if check["status"] == "warn"]
    if failures:
        state = "failed"
        summary = (
            f"{len(failures)} check(s) failed. The stored verdict does not agree with "
            "the pinned manifest or the on-chain record."
        )
    elif warnings:
        state = "verified_with_warnings"
        summary = (
            "The checks that could run passed, but some evidence was unavailable or "
            "predates the current workflow. Review the warnings before relying on it."
        )
    else:
        state = "verified"
        summary = (
            "Database, IPFS manifest, auditor signature and on-chain record agree. "
            "Every check passed."
        )

    return {
        "report_id": report.id,
        "company_id": report.company_id,
        "reporting_period": report.reporting_period,
        "score": report.provisional_score,
        "state": state,
        "summary": summary,
        "checks": checks,
        "manifest": _manifest_snapshot(manifest),
        "verdict_cid": report.verdict_cid,
        "tx_hash": report.tx_hash,
        "receipt_digest": build_receipt(report)["receipt_digest"]["value"],
    }
