from __future__ import annotations

import os

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.db.database import SessionLocal, engine

SAMPLE_JUNIOR_PROFILES = (
    {
        "source_lawyer_id": "J001",
        "name": "Sample Junior Advocate 1",
        "specialization": "Document Preparation",
        "experience": 1,
        "location": "Bengaluru",
        "languages": "Kannada, English",
        "consultation_fee": 250,
        "description": (
            "Fictional demo profile for testing supervised recommendations. "
            "Not a real lawyer or legal service provider."
        ),
        "availability": "Demo Only",
        "practice_level": "junior",
        "supervisor_name": "Demo Supervising Advocate A",
    },
    {
        "source_lawyer_id": "J002",
        "name": "Sample Law Intern 2",
        "specialization": "Notary Services",
        "experience": 0,
        "location": "Mysuru",
        "languages": "Kannada, English",
        "consultation_fee": 150,
        "description": (
            "Fictional demo profile for testing supervised recommendations. "
            "Not a real lawyer or legal service provider."
        ),
        "availability": "Demo Only",
        "practice_level": "intern",
        "supervisor_name": "Demo Supervising Advocate B",
    },
)


def seed_sample_junior_lawyers(db: Session) -> dict[str, int]:
    """Create fictional, unlinked junior profiles without overwriting existing rows."""
    columns = {
        column["name"] for column in inspect(db.get_bind()).get_columns("lawyers")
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
        "practice_level",
        "supervisor_name",
    }
    if not required_columns <= columns:
        raise RuntimeError(
            "Apply the lawyer profile and junior profile migrations before seeding."
        )

    created = 0
    existing = 0
    with db.begin():
        for profile in SAMPLE_JUNIOR_PROFILES:
            row = db.execute(
                text("""
                    SELECT name, specialization, description, is_demo, auth_user_id,
                           practice_level, supervisor_name
                    FROM lawyers
                    WHERE source_lawyer_id = :source_lawyer_id
                """),
                {"source_lawyer_id": profile["source_lawyer_id"]},
            ).mappings().first()
            if row is not None:
                matches_sample = (
                    row["name"] == profile["name"]
                    and row["specialization"] == profile["specialization"]
                    and row["description"] == profile["description"]
                    and bool(row["is_demo"])
                    and row["auth_user_id"] is None
                    and row["practice_level"] == profile["practice_level"]
                    and row["supervisor_name"] == profile["supervisor_name"]
                )
                if not matches_sample:
                    raise RuntimeError(
                        f"Profile ID {profile['source_lawyer_id']} is already in use "
                        "by a non-matching lawyer profile."
                    )
                existing += 1
                continue

            db.execute(
                text("""
                    INSERT INTO lawyers
                        (source_lawyer_id, name, specialization, experience,
                         location, languages, consultation_fee, description,
                         availability, is_active, is_demo, auth_user_id,
                         practice_level, supervisor_name)
                    VALUES
                        (:source_lawyer_id, :name, :specialization, :experience,
                         :location, :languages, :consultation_fee, :description,
                         :availability, 1, 1, NULL, :practice_level, :supervisor_name)
                """),
                profile,
            )
            created += 1

    return {"created": created, "existing": existing}


def _require_local_development_database() -> None:
    if os.getenv("APP_ENV", "").casefold() != "development":
        raise RuntimeError("Sample seeding is permitted only with APP_ENV=development.")
    if not (engine.url.database or "").casefold().endswith(("_dev", "_development")):
        raise RuntimeError("Sample seeding requires a development database name.")
    if (engine.url.host or "").casefold() not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Sample seeding is restricted to a local database host.")
    if engine.dialect.name not in {"mysql", "mariadb"}:
        raise RuntimeError("Sample seeding requires the configured local MySQL database.")


def main() -> None:
    _require_local_development_database()
    with SessionLocal() as db:
        counts = seed_sample_junior_lawyers(db)
    print(
        "Sample junior lawyer seed complete: "
        f"{counts['created']} created, {counts['existing']} already present."
    )


if __name__ == "__main__":
    main()
