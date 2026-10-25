from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class TicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=10000)
    category: Literal[
        "Login/Access",
        "Case Management",
        "Document Upload",
        "Dataset Management",
        "Technical Issue",
        "Other",
    ]
    priority: Literal["Low", "Medium", "High", "Critical"] = "Medium"


class TicketUpdate(BaseModel):
    status: Literal["open", "in_progress", "resolved", "closed"] | None = None
    assigned_admin_id: int | None = None
    resolution_notes: str | None = Field(default=None, max_length=5000)


class TicketNoteCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class TicketResponse(BaseModel):
    id: int
    ticket_key: str
    subject: str
    description: str
    category: str
    priority: str
    status: str
    requester_email: str
    assigned_admin_email: str | None
    resolution_notes: str | None
    created_at: datetime
    updated_at: datetime


class TicketStatusHistoryResponse(BaseModel):
    previous_status: str | None
    new_status: str
    note: str | None
    changed_by_email: str
    created_at: datetime


class TicketInternalNoteResponse(BaseModel):
    body: str
    author_email: str
    created_at: datetime
