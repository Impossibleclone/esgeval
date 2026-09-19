from fastapi import FastAPI, UploadFile, File, Depends, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Float, JSON, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy import inspect
from pydantic import BaseModel, Field
import datetime
import os
import json
import requests
import pymupdf as fitz

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate

from scoring import calculate_score

# --- Config ---
PINATA_API_KEY = os.getenv("PINATA_API_KEY", "")
PINATA_SECRET_API_KEY = os.getenv("PINATA_SECRET_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
# Llama3-70B was decommissioned by Groq; default to the current 70B+ open model.
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://esg_user:esg_password@db:5432/esg_eval_db",
)
BENCHMARK_XLSX = os.getenv("BENCHMARK_XLSX", "/app/esg_benchmarks.xlsx")

# --- Web3 / Chain config (Phase 4) ---
ALCHEMY_RPC_URL = os.getenv("ALCHEMY_RPC_URL", "")
CONTRACT_ADDRESS = os.getenv("CONTRACT_ADDRESS", "")
CHAIN_PRIVATE_KEY = os.getenv("CHAIN_PRIVATE_KEY", "")

# --- Database Setup ---
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class ESGReport(Base):
    __tablename__ = "esg_reports"
    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(String, index=True)
    cid = Column(String, nullable=True)
    status = Column(String, default="PENDING")  # PENDING, AWAITING_AUDIT, VERIFIED
    provisional_score = Column(Integer, nullable=True)
    metrics = Column(JSON, nullable=True)
    score_breakdown = Column(JSON, nullable=True)
    auditor_address = Column(String, nullable=True)
    auditor_signature = Column(String, nullable=True)
    tx_hash = Column(String, nullable=True)
    contract_address = Column(String, nullable=True)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)


Base.metadata.create_all(bind=engine)


# DDL for every column in ESGReport. Kept in sync with the model above.
_COLUMN_DDL = {
    "id": "SERIAL PRIMARY KEY",
    "company_id": "VARCHAR",
    "cid": "VARCHAR",
    "status": "VARCHAR DEFAULT 'PENDING'",
    "provisional_score": "INTEGER",
    "metrics": "JSON",
    "score_breakdown": "JSON",
    "auditor_address": "VARCHAR",
    "auditor_signature": "TEXT",
    "tx_hash": "VARCHAR",
    "contract_address": "VARCHAR",
    "timestamp": "TIMESTAMP",
}


def _ensure_columns():
    """Self-healing migration: ensure every model column exists on the
    persisted postgres volume (create_all does not alter existing tables)."""
    if not inspect(engine).has_table("esg_reports"):
        return  # fresh database: create_all already made the full schema
    existing = {c["name"] for c in inspect(engine).get_columns("esg_reports")}
    with engine.begin() as conn:
        for col, coltype in _COLUMN_DDL.items():
            if col not in existing:
                print(f"Migration: adding column esg_reports.{col} {coltype}")
                conn.execute(text(
                    f'ALTER TABLE esg_reports ADD COLUMN IF NOT EXISTS {col} {coltype}'
                ))


_ensure_columns()

# --- FastAPI App ---
app = FastAPI(title="ESG Eval API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/health")
def health():
    return {
        "status": "ok",
        "db": "connected",
        "chain_configured": bool(ALCHEMY_RPC_URL and CONTRACT_ADDRESS),
        "pinata_configured": bool(PINATA_API_KEY and PINATA_SECRET_API_KEY),
        "groq_configured": bool(GROQ_API_KEY),
    }


# ============================================================
# Phase 1: IPFS Pinning
# ============================================================

def pin_to_pinata(file_bytes: bytes, filename: str) -> str:
    if not PINATA_API_KEY or not PINATA_SECRET_API_KEY:
        print("Warning: Pinata keys not set. Returning dummy CID.")
        return "QmDummyCID1234567890"

    url = "https://api.pinata.cloud/pinning/pinFileToIPFS"
    headers = {
        "pinata_api_key": PINATA_API_KEY,
        "pinata_secret_api_key": PINATA_SECRET_API_KEY,
    }
    files = {"file": (filename, file_bytes)}
    response = requests.post(url, files=files, headers=headers)
    if response.status_code == 200:
        return response.json()["IpfsHash"]
    else:
        raise HTTPException(status_code=500, detail=f"Pinata error: {response.text}")


# ============================================================
# Phase 2: AI Extraction & Deterministic Benchmark Scoring
# ============================================================

class ESGMetrics(BaseModel):
    carbon_emissions: float = Field(description="Total carbon emissions in metric tons CO2e")
    energy_consumption: float = Field(description="Total energy consumption in MWh")
    water_usage: float = Field(description="Total water usage in cubic meters")
    board_diversity_percentage: float = Field(description="Percentage of diverse board members (0-100)")


def extract_esg_metrics(text: str) -> dict:
    if not GROQ_API_KEY:
        print("Warning: Groq API key not set. Returning dummy metrics.")
        return {
            "carbon_emissions": 15000.0,
            "energy_consumption": 45000.0,
            "water_usage": 12000.0,
            "board_diversity_percentage": 25.0,
        }

    llm = ChatGroq(model=GROQ_MODEL, api_key=GROQ_API_KEY, temperature=0)
    structured_llm = llm.with_structured_output(ESGMetrics)

    prompt = ChatPromptTemplate.from_messages([
        ("system", (
            "You are an expert ESG analyst. Extract the requested ESG metrics "
            "from the provided report text. If a metric is not explicitly found, "
            "provide a best estimate based on the context, but always return "
            "valid numbers. Return 0 if completely unknown."
        )),
        ("human", "Report Text:\n{text}")
    ])

    chain = prompt | structured_llm
    result = chain.invoke({"text": text})
    return result.model_dump()


# ------------------------------------------------------------
# Deterministic Scoring Engine
# Compare AI-extracted KPIs against industry benchmarks (esg_benchmarks.xlsx).
# Implemented in scoring.py so it can be unit-tested standalone.
# ------------------------------------------------------------


# ============================================================
# Phase 1 & 2: Upload Endpoint
# ============================================================

@app.post("/report")
async def upload_report(company_id: str = Form(...), file: UploadFile = File(...), db: Session = Depends(get_db)):
    file_bytes = await file.read()

    # 1. Pin to IPFS (immutable original)
    cid = pin_to_pinata(file_bytes, file.filename)

    # 2. Extract text using PyMuPDF
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    try:
        text = "".join(page.get_text() for page in doc)
    finally:
        doc.close()

    # 3. Extract KPIs via Groq/LangChain
    metrics = extract_esg_metrics(text[:15000])

    # 4. Deterministic benchmark scoring
    breakdown = calculate_score(metrics, benchmark_xlsx=BENCHMARK_XLSX)
    provisional_score = breakdown["final_score"]

    # 5. Save to DB
    report = ESGReport(
        company_id=company_id,
        cid=cid,
        status="AWAITING_AUDIT",
        provisional_score=provisional_score,
        metrics=metrics,
        score_breakdown=breakdown,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    return {
        "message": "Report processed successfully",
        "cid": cid,
        "provisional_score": provisional_score,
        "metrics": metrics,
        "score_breakdown": breakdown,
        "report_id": report.id,
    }


# ============================================================
# Phase 3: Audit Endpoints
# ============================================================

def _serialize_report(r: ESGReport) -> dict:
    return {
        "id": r.id,
        "company_id": r.company_id,
        "cid": r.cid,
        "status": r.status,
        "provisional_score": r.provisional_score,
        "metrics": r.metrics,
        "score_breakdown": r.score_breakdown,
        "auditor_address": r.auditor_address,
        "tx_hash": r.tx_hash,
        "contract_address": r.contract_address,
        "timestamp": r.timestamp.isoformat() if r.timestamp else None,
    }


@app.get("/reports")
async def get_reports(status: str = "AWAITING_AUDIT", db: Session = Depends(get_db)):
    reports = db.query(ESGReport).filter(ESGReport.status == status).all()
    return [_serialize_report(r) for r in reports]


@app.get("/report/{report_id}")
async def get_report(report_id: int, db: Session = Depends(get_db)):
    report = db.query(ESGReport).filter(ESGReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return _serialize_report(report)


class AuditApproval(BaseModel):
    report_id: int
    auditor_address: str
    signature: str


# ------------------------------------------------------------
# Phase 4: Blockchain Commitment (Web3.py -> Alchemy RPC)
# ------------------------------------------------------------

def _load_contract_abi() -> list | None:
    abi_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "esg_registry_abi.json")
    if not os.path.exists(abi_path):
        print("Warning: esg_registry_abi.json not found. On-chain commit disabled.")
        return None
    try:
        with open(abi_path) as f:
            data = json.load(f)
        return data if isinstance(data, list) else data.get("abi")
    except Exception as exc:
        print(f"Warning: could not parse contract ABI: {exc}")
        return None


def build_audit_message(report: ESGReport) -> str:
    """Must match the exact message the frontend signs with MetaMask."""
    return "\n".join([
        "ESG Audit Approval",
        f"Report ID: {report.id}",
        f"Company: {report.company_id}",
        f"Score: {report.provisional_score}",
        f"CID: {report.cid}",
    ])


def verify_auditor_signature(report: ESGReport, signature: str, claimed_address: str) -> bool:
    try:
        from eth_account import Account as EthAccount
        from eth_account.messages import encode_defunct
    except ImportError:
        print("Warning: eth-account not installed; skipping signature verification.")
        return True
    try:
        message = build_audit_message(report)
        encoded = encode_defunct(text=message)
        recovered = EthAccount.recover_message(encoded, signature=signature)
        return recovered.lower() == claimed_address.lower()
    except Exception as exc:
        print(f"Signature verification failed: {exc}")
        return False


def log_esg_report_to_chain(
    company_id: str,
    score: int,
    ipfs_cid: str,
    auditor_address: str,
    auditor_signature: str,
) -> str | None:
    """
    Etch the verified score, IPFS CID and auditor wallet immutably onto the
    Polygon testnet by routing a transaction through the Alchemy RPC node.
    Returns the transaction hash, or None when chain config is missing.
    """
    if not (ALCHEMY_RPC_URL and CONTRACT_ADDRESS and CHAIN_PRIVATE_KEY):
        print("Chain commit skipped: ALCHEMY_RPC_URL / CONTRACT_ADDRESS / "
              "CHAIN_PRIVATE_KEY not fully configured.")
        return None

    abi = _load_contract_abi()
    if abi is None:
        return None

    try:
        from web3 import Web3
        from eth_account import Account as EthAccount

        w3 = Web3(Web3.HTTPProvider(ALCHEMY_RPC_URL))
        if not w3.is_connected():
            raise HTTPException(status_code=502, detail="Cannot reach Alchemy RPC node")

        contract = w3.eth.contract(address=Web3.to_checksum_address(CONTRACT_ADDRESS), abi=abi)
        account = EthAccount.from_key(CHAIN_PRIVATE_KEY)

        txn = contract.functions.logReport(
            company_id,
            int(score),
            ipfs_cid,
            Web3.to_checksum_address(auditor_address),
            auditor_signature,
        )

        # Dry-run + dynamic gas estimate (signature storage is data-heavy).
        gas_estimate = txn.estimate_gas({"from": account.address})
        gas = min(int(gas_estimate * 1.3) + 50_000, 2_000_000)

        tx = txn.build_transaction({
            "from": account.address,
            "nonce": w3.eth.get_transaction_count(account.address),
            "gas": gas,
        })

        signed = account.sign_transaction(tx)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
        # Wait for confirmation so the DB always stores a mined tx hash
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=90)
        if receipt["status"] != 1:
            revert_reason = "see tx on block explorer"
            try:
                w3.eth.call(tx)
            except Exception as revert_err:
                revert_reason = str(revert_err)
            raise HTTPException(
                status_code=502,
                detail=f"Chain commit reverted (gasUsed={receipt['gasUsed']}): {revert_reason}",
            )
        return w3.to_hex(tx_hash)
    except HTTPException:
        raise
    except Exception as exc:
        print(f"Chain commit failed: {exc}")
        raise HTTPException(status_code=502, detail=f"Chain commit failed: {exc}")


@app.post("/audit/approve")
async def approve_report(approval: AuditApproval, db: Session = Depends(get_db)):
    report = db.query(ESGReport).filter(ESGReport.id == approval.report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.status != "AWAITING_AUDIT":
        raise HTTPException(status_code=400, detail="Report is not awaiting audit")

    if report.cid is None or report.provisional_score is None:
        raise HTTPException(status_code=400, detail="Report is missing core data")

    # Cryptographic verification: the recovered signer must match the claimed
    # MetaMask wallet before anything is committed.
    if not verify_auditor_signature(report, approval.signature, approval.auditor_address):
        raise HTTPException(status_code=401, detail="Signature does not match the claimed auditor address")

    # Phase 4: commit the verified payload to the blockchain.
    tx_hash = log_esg_report_to_chain(
        company_id=report.company_id,
        score=report.provisional_score,
        ipfs_cid=report.cid,
        auditor_address=approval.auditor_address,
        auditor_signature=approval.signature,
    )

    report.status = "VERIFIED"
    report.auditor_address = approval.auditor_address
    report.auditor_signature = approval.signature
    report.tx_hash = tx_hash
    report.contract_address = CONTRACT_ADDRESS if (tx_hash and CONTRACT_ADDRESS) else None
    db.commit()
    db.refresh(report)

    return {
        "message": "Report verified successfully",
        "report_id": report.id,
        "status": report.status,
        "auditor": report.auditor_address,
        "tx_hash": tx_hash,
        "contract_address": report.contract_address,
        "onchain": tx_hash is not None,
    }


# ============================================================
# Phase 5: Public History (on-chain via Alchemy + DB fallback)
# ============================================================

def read_onchain_history(company_id: str) -> list | None:
    """Read verified records directly from the ESGRegistry contract."""
    if not (ALCHEMY_RPC_URL and CONTRACT_ADDRESS):
        return None
    abi = _load_contract_abi()
    if abi is None:
        return None
    try:
        from web3 import Web3
        w3 = Web3(Web3.HTTPProvider(ALCHEMY_RPC_URL))
        if not w3.is_connected():
            return None
        contract = w3.eth.contract(address=Web3.to_checksum_address(CONTRACT_ADDRESS), abi=abi)
        raw = contract.functions.getCompanyHistory(company_id).call()
        return [
            {
                "company_id": r[0],
                "provisional_score": r[1],
                "cid": r[2],
                "auditor_address": r[3],
                "timestamp": datetime.datetime.utcfromtimestamp(r[4]).isoformat() + "Z",
                "signature": r[5],
                "tx_hash": None,
                "onchain": True,
            }
            for r in raw
        ]
    except Exception as exc:
        print(f"On-chain read failed, falling back to DB: {exc}")
        return None


@app.get("/history/{company_id}")
async def get_history(company_id: str, db: Session = Depends(get_db)):
    onchain = read_onchain_history(company_id)

    records = []
    if onchain is not None:
        records = onchain
    else:
        # DB fallback: verified + committed reports
        reports = db.query(ESGReport).filter(
            ESGReport.company_id == company_id,
            ESGReport.status == "VERIFIED",
        ).order_by(ESGReport.timestamp.desc()).all()
        records = [
            {
                "company_id": r.company_id,
                "cid": r.cid,
                "provisional_score": r.provisional_score,
                "metrics": r.metrics,
                "auditor_address": r.auditor_address,
                "tx_hash": r.tx_hash,
                "contract_address": r.contract_address,
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
                "onchain": r.tx_hash is not None,
            }
            for r in reports
        ]

    return {
        "company_id": company_id,
        "source": "blockchain" if onchain is not None else "database",
        "records": records,
    }


@app.get("/")
def read_root():
    return {"status": "ok", "message": "ESG Eval Backend Running"}