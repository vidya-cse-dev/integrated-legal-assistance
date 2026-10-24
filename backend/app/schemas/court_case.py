from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class CourtCaseCreate(BaseModel):
    case_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=2, max_length=250)
    case_type: str = Field(min_length=2, max_length=100)
    court_name: str = Field(min_length=2, max_length=200)
    filing_date: date
    next_hearing_date: date | None = None
    description: str | None = Field(default=None, max_length=5000)


class CourtCaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_number: str
    title: str
    case_type: str
    court_name: str
    status: str
    filing_date: date
    next_hearing_date: date | None
    description: str | None
    created_at: datetime