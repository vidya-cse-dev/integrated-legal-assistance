from __future__ import annotations

import os

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.db.database import SessionLocal, engine

PRESENTATION_JUNIOR_PROFILES = (
    {
        "source_lawyer_id": "J001",
        "name": "Aarav Kulkarni",
        "specialization": "Document Preparation",
        "experience": 1,
        "location": "Bengaluru",
        "languages": "Kannada, English",
        "consultation_fee": 250,
        "description": (
            "Supports document preparation and routine legal paperwork under "
            "the supervision of Aakash Gupta."
        ),
        "availability": "Weekdays",
        "practice_level": "junior",
        "supervisor_name": "Aakash Gupta",
    },
    {
        "source_lawyer_id": "J002",
        "name": "Meera Iyer",
        "specialization": "Notary Services",
        "experience": 0,
        "location": "Mysuru",
        "languages": "Kannada, English",
        "consultation_fee": 150,
        "description": (
            "Assists with notary application paperwork under the supervision "
            "of Aakash Gupta."
        ),
        "availability": "Weekdays",
        "practice_level": "intern",
        "supervisor_name": "Aakash Gupta",
    },
)


def update_junior_presentation_profiles(db: Session) -> dict[str, int]:
    """Update existing presentation-only junior profiles without creating accounts."""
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
            "Apply the lawyer profile and junior profile migrations before updating."
        )

    updated = 0
    missing = 0
    with db.begin():
        for profile in PRESENTATION_JUNIOR_PROFILES:
            row = db.execute(
                text("""
                    SELECT is_demo, auth_user_id, practice_level
                    FROM lawyers
                    WHERE source_lawyer_id = :source_lawyer_id
                """),
                {"source_lawyer_id": profile["source_lawyer_id"]},
            ).mappings().first()
            if row is None:
                missing += 1
                continue

            if (
                not bool(row["is_demo"])
                or row["auth_user_id"] is not None
                or row["practice_level"] != profile["practice_level"]
            ):
                raise RuntimeError(
                    f"Profile ID {profile['source_lawyer_id']} is not an "
                    "unlinked presentation junior profile."
                )

            supervisor_exists = db.execute(
                text("""
                    SELECT 1
                    FROM lawyers
                    WHERE name = :supervisor_name
                      AND is_active = 1
                      AND is_demo = 0
                      AND practice_level = 'licensed'
                    LIMIT 1
                """),
                {"supervisor_name": profile["supervisor_name"]},
            ).first()
            if supervisor_exists is None:
                raise RuntimeError(
                    f"Supervisor {profile['supervisor_name']} is not an active "
                    "licensed lawyer profile."
                )

            db.execute(
                text("""
                    UPDATE lawyers
                    SET name = :name,
                        description = :description,
                        availability = :availability,
                        supervisor_name = :supervisor_name
                    WHERE source_lawyer_id = :source_lawyer_id
                      AND is_demo = 1
                      AND auth_user_id IS NULL
                      AND practice_level = :practice_level
                """),
                profile,
            )
            updated += 1

    return {"updated": updated, "missing": missing}


def _require_local_development_database() -> None:
    if os.getenv("APP_ENV", "").casefold() != "development":
        raise RuntimeError("Profile updates are permitted only with APP_ENV=development.")
    if not (engine.url.database or "").casefold().endswith(("_dev", "_development")):
        raise RuntimeError("Profile updates require a development database name.")
    if (engine.url.host or "").casefold() not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Profile updates are restricted to a local database host.")
    if engine.dialect.name not in {"mysql", "mariadb"}:
        raise RuntimeError("Profile updates require the configured local MySQL database.")


def main() -> None:
    _require_local_development_database()
    with SessionLocal() as db:
        counts = update_junior_presentation_profiles(db)
    print(
        "Junior presentation profile update complete: "
        f"{counts['updated']} updated, {counts['missing']} missing."
    )


if __name__ == "__main__":
    main()
