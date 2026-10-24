from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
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

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )