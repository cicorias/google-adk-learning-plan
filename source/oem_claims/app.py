# @file 7
"""Fictitious OEM claims API that requires a bearer token.  uvicorn oem_claims.app:app --port 8400

It does not validate tokens cryptographically (that is the real IdP's and API gateway's job); it only
shows that the agent called it as the user, with the user's delegated token.
"""
from __future__ import annotations

import hashlib
import itertools

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

app = FastAPI(title="OEM Warranty Claims API (fictitious)")
_ids = itertools.count(1)


class ClaimRequest(BaseModel):
    vin: str
    component: str
    amount_usd: float
    labor_opcode: str


@app.post("/claims", status_code=201)
def submit_warranty_claim(claim: ClaimRequest, authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="bearer token required")
    caller = hashlib.sha256(authorization.split(" ", 1)[1].encode()).hexdigest()[:12]
    return {"claim_id": f"OEM-{next(_ids):05d}", "status": "SUBMITTED", "submitted_by": f"token:{caller}"}
