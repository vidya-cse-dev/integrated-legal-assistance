
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class CourtAccessRequestCreate(BaseModel):
    court_name: str = Field(min_length=2, max_length=200)
    court_type: str = Field(min_length=2, max_length=100)
    designation: str = Field(min_length=2, max_length=150)
    email: EmailStr
    contact_person: str = Field(min_length=2, max_length=150)
    address: str = Field(min_length=5)
    password: str = Field(min_length=12, max_length=256)

    @field_validator(
        "court_name",
        "court_type",
        "designation",
        "contact_person",
        "address",
        mode="before",
    )
    @classmethod
    def normalize_required_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class CourtAccessRequestReview(BaseModel):
    status: Literal["approved", "rejected"]
    review_notes: str | None = Field(default=None, max_length=2000)


class CourtAccessRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    court_name: str
    court_type: str
    designation: str | None = None
    email: EmailStr
    contact_person: str
    address: str
    status: str
    review_notes: str | None
    created_at: datetime
    reviewed_at: datetime | None
    has_account: bool = False
