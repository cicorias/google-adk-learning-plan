# @file 1
"""Structured data the agents exchange."""
from __future__ import annotations

from pydantic import BaseModel, Field


class ClaimDraft(BaseModel):
    """Fields extracted from a dealer's free-text message."""

    vin: str | None = Field(None, description="17-character vehicle identification number")
    mileage: int | None = Field(None, description="Odometer reading in miles")
    component: str | None = Field(None, description="Failed component, e.g. transmission, catalytic converter")
    symptom: str | None = Field(None, description="Customer complaint in a few words")
    dtc_codes: list[str] = Field(default_factory=list, description="Diagnostic trouble codes such as P0730")
