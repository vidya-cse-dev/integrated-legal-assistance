from datetime import date, datetime

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CourtCaseCreate(BaseModel):
    case_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=2, max_length=250)
    case_type: str = Field(min_length=2, max_length=100)
    court_name: str = Field(min_length=2, max_length=200)
    filing_date: date
    status: Literal["pending", "disposed"] = "pending"
    decision_date: date | None = None
    next_hearing_date: date | None = None
    description: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def validate_case_dates(self):
        if self.decision_date and self.decision_date < self.filing_date:
            raise ValueError("Decision date cannot be earlier than filing date.")
        if self.next_hearing_date and self.next_hearing_date < self.filing_date:
            raise ValueError("Next hearing date cannot be earlier than filing date.")
        if self.status == "disposed" and self.decision_date is None:
            raise ValueError("A decision date is required for a disposed case.")
        if self.status == "pending" and self.decision_date is not None:
            raise ValueError("A pending case cannot have a decision date.")
        if self.status == "disposed" and self.next_hearing_date is not None:
            raise ValueError("A disposed case cannot have a next hearing date.")
        return self


class CourtCaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_number: str
    title: str
    case_type: str
    court_name: str
    status: str
    filing_date: date
    decision_date: date | None
    next_hearing_date: date | None
    description: str | None
    created_at: datetime