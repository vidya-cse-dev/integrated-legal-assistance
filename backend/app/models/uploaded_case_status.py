from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class UploadedCaseStatus(Base):
    __tablename__ = "uploaded_case_statuses"
    __table_args__ = (
        UniqueConstraint(
            "dataset_id",
            "case_key",
            name="uq_uploaded_case_status_dataset_case",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("dataset_uploads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_number: Mapped[str] = mapped_column(String(100), nullable=False)
    case_key: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    case_type: Mapped[str] = mapped_column(String(100), nullable=False)
    court_name: Mapped[str] = mapped_column(String(200), nullable=False)
    filing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    workflow_stage: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )
    status_source: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified"
    )
    decision_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    public_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    lawyer_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    updated_by_id: Mapped[int] = mapped_column(
        ForeignKey("auth_users.id"),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
