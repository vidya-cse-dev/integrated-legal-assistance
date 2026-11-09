from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class DatasetUpload(Base):
    __tablename__ = "dataset_uploads"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, index=True
    )

    filename: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    stored_filename: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True
    )

    uploaded_by: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    uploaded_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("auth_users.id"), nullable=True, index=True
    )

    source_type: Mapped[str] = mapped_column(
        String(80), nullable=False, default="unknown"
    )

    processing_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="unknown"
    )

    validation_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )

    approval_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )

    validation_report: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    review_notes: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )

    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )