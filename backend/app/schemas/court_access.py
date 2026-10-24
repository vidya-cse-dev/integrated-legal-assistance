
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class CourtAccessRequestCreate(BaseModel):
    court_name: str = Field(min_length=2, max_length=200)
    court_type: str = Field(min_length=2, max_length=100)
    email: EmailStr
    contact_person: str = Field(min_length=2, max_length=150)
    address: str = Field(min_length=5)


class CourtAccessRequestReview(BaseModel):
    status: Literal["approved", "rejected"]
    review_notes: str | None = Field(default=None, max_length=2000)


class CourtAccessRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    court_name: str
    court_type: str
    email: EmailStr
    contact_person: str
    address: str
    status: str
    review_notes: str | None
    created_at: datetime
    reviewed_at: datetime | None
