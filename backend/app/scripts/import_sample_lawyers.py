import csv
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.db.database import SessionLocal

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_LAWYERS_CSV = PROJECT_ROOT / "datasets" / "sample_lawyers_100.csv"
EXPECTED_RECORDS = 100
EXPECTED_COLUMNS = {
    "lawyer_id",
    "lawyer_name",
    "specialization",
    "city",
    "experience_years",
    "languages",
    "consultation_fee_inr",
    "availability",
    "is_sample_data",
}
AVAILABILITY_VALUES = {"Available", "Accepting Requests", "Limited Slots"}


def load_sample_lawyers(csv_path: Path = SAMPLE_LAWYERS_CSV) -> list[dict[str, Any]]:
    with csv_path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None or not EXPECTED_COLUMNS.issubset(reader.fieldnames):
            raise ValueError("The lawyer CSV does not contain all required columns.")

        rows = list(reader)

    if len(rows) != EXPECTED_RECORDS:
        raise ValueError(
            f"Expected {EXPECTED_RECORDS} sample lawyer rows; found {len(rows)}."
        )

    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for row in rows:
        source_id = (row["lawyer_id"] or "").strip()
        if not re.fullmatch(r"L\d{3}", source_id) or source_id in seen_ids:
            raise ValueError(f"Invalid or duplicate lawyer_id: {source_id!r}.")
        seen_ids.add(source_id)

        if (row["is_sample_data"] or "").strip().casefold() not in {"true", "1", "yes"}:
            raise ValueError(f"{source_id} is not marked as sample data.")

        name = (row["lawyer_name"] or "").strip()
        specialization = (row["specialization"] or "").strip()
        city = (row["city"] or "").strip()
        languages = [
            language.strip()
            for language in (row["languages"] or "").split(",")
            if language.strip()
        ]
        availability = (row["availability"] or "").strip()
        if not all((name, specialization, city, languages)):
            raise ValueError(f"{source_id} has a missing required value.")
        if availability not in AVAILABILITY_VALUES:
            raise ValueError(f"{source_id} has an unsupported availability value.")

        try:
            experience = int(row["experience_years"])
            fee = Decimal(row["consultation_fee_inr"])
        except (TypeError, ValueError, InvalidOperation) as exc:
            raise ValueError(f"{source_id} has an invalid numeric value.") from exc
        if experience < 0 or experience > 80 or fee < 0:
            raise ValueError(f"{source_id} has an out-of-range numeric value.")

        records.append({
            "source_lawyer_id": source_id,
            "name": name,
            "specialization": specialization,
            "experience": experience,
            "location": city,
            "languages": ", ".join(languages),
            "consultation_fee": fee,
            "description": (
                "Sample profile from the supplied NyayaMarga dataset. "
                "Demo data only; this profile is not a verified advocate."
            ),
            "availability": availability,
        })

    if len(seen_ids) != EXPECTED_RECORDS:
        raise ValueError("The lawyer CSV does not contain 100 unique IDs.")
    return records


def import_sample_lawyers(db: Session, csv_path: Path = SAMPLE_LAWYERS_CSV) -> int:
    columns = {
        column["name"]
        for column in inspect(db.get_bind()).get_columns("lawyers")
    }
    required_columns = {
        "source_lawyer_id",
        "name",
        "specialization",
        "experience",
        "location",
        "languages",
        "consultation_fee",
        "description",
        "availability",
        "is_active",
        "is_demo",
        "auth_user_id",
    }
    if not required_columns.issubset(columns):
        raise RuntimeError(
            "Apply migration 009 before importing the sample lawyer dataset."
        )

    records = load_sample_lawyers(csv_path)
    existing_ids = set(db.execute(
        text(
            "SELECT source_lawyer_id FROM lawyers "
            "WHERE source_lawyer_id IS NOT NULL"
        )
    ).scalars())
    new_records = [
        record for record in records
        if record["source_lawyer_id"] not in existing_ids
    ]

    if new_records:
        insert_records = [
            {
                **record,
                "consultation_fee": str(record["consultation_fee"]),
            }
            for record in new_records
        ]
        db.execute(
            text("""
                INSERT INTO lawyers
                    (source_lawyer_id, name, specialization, experience, location,
                     languages, consultation_fee, description, availability,
                     is_active, is_demo, auth_user_id)
                VALUES
                    (:source_lawyer_id, :name, :specialization, :experience, :location,
                     :languages, :consultation_fee, :description, :availability,
                     1, 1, NULL)
            """),
            insert_records,
        )
    db.commit()
    return len(new_records)


def main() -> None:
    with SessionLocal() as db:
        imported = import_sample_lawyers(db)
        total = db.execute(
            text("SELECT COUNT(*) FROM lawyers WHERE source_lawyer_id IS NOT NULL")
        ).scalar_one()
    print(f"Imported {imported} new sample lawyer profiles; {total} source profiles are present.")


if __name__ == "__main__":
    main()
