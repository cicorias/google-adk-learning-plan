# @file 3
"""Fictitious labor-times REST API, described by openapi.yaml.  uvicorn labor_api.app:app --port 8300"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException

app = FastAPI(title="Labor Times API (fictitious)")

OPERATIONS = [
    {"opcode": "TR-210", "component": "transmission", "description": "Replace transmission control module",
     "hours": 1.8},
    {"opcode": "TR-450", "component": "transmission", "description": "Replace transmission assembly", "hours": 7.5},
    {"opcode": "EM-110", "component": "catalytic converter", "description": "Replace catalytic converter",
     "hours": 2.1},
    {"opcode": "EL-030", "component": "infotainment", "description": "Reflash infotainment head unit", "hours": 0.6},
]


@app.get("/labor/operations")
def search_labor_operations(component: str) -> list[dict]:
    return [op for op in OPERATIONS if op["component"] == component.strip().lower()]


@app.get("/labor/operations/{opcode}")
def get_labor_operation(opcode: str) -> dict:
    for op in OPERATIONS:
        if op["opcode"] == opcode.upper():
            return op
    raise HTTPException(status_code=404, detail="unknown opcode")
