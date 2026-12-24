"""
Schemas for the admin panel.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AdminIndexRow(BaseModel):
    """One user's index and the outcome of its latest build."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    owner_email: str
    owner_name: str | None
    method: str
    generation_prompt: str | None
    outcome: str
    error: str | None
    companies: int
    created_at: datetime
    updated_at: datetime


class AdminIndexList(BaseModel):
    """A page of indices, with totals per outcome for the current search."""

    items: list[AdminIndexRow]
    total: int
    counts: dict[str, int]
