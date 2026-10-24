
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class CourtCase(Base):
    __tablename__ = "court_cases"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, index=True
    )

    case_number: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )

    title: Mapped[str] = mapped_column(
        String(250), nullable=False
    )

    case_type: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    court_name: Mapped[str] = mapped_column(
        String(200), nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending", index=True
    )

    filing_date: Mapped[date] = mapped_column(
        Date, nullable=False
    )

    decision_date: Mapped[date | None] = mapped_column(
        Date, nullable=True
    )

    next_hearing_date: Mapped[date | None] = mapped_column(
        Date, nullable=True
    )

    description: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )
