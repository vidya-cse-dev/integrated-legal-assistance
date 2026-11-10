from __future__ import annotations

import argparse
import csv
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.db.database import SessionLocal, engine
from app.models.auth_user import AuthUser
from app.scripts.import_sample_lawyers import (
    SAMPLE_LAWYERS_CSV,
    load_sample_lawyers,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CREDENTIALS_PATH = PROJECT_ROOT / "lawyer_login_credentials.csv"
INITIAL_PASSWORD = "123#legal"
EMAIL_DOMAIN = "gmail.com"


def _email_slug(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name)
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii").casefold()
    slug = re.sub(r"[^a-z0-9]+", "", ascii_name)
    if not slug:
        raise ValueError(f"Lawyer name cannot form a login email: {name!r}.")
    return slug


def _login_emails(records: list[dict[str, Any]]) -> list[str]:
    bases = [_email_slug(record["name"]) for record in records]
    totals = Counter(bases)
    seen: Counter[str] = Counter()
    emails = []
    for base in bases:
        seen[base] += 1
        username = (
            base
            if totals[base] == 1 or seen[base] == 1
            else f"{base}{seen[base]}"
        )
        emails.append(f"{username}@{EMAIL_DOMAIN}")
    if len(set(emails)) != len(records):
        raise ValueError("Generated lawyer login emails are not unique.")
    return emails


def _validate_profile_schema(db: Session) -> set[str]:
    inspector = inspect(db.get_bind())
    if not inspector.has_table("lawyers") or not inspector.has_table("auth_users"):
        raise RuntimeError("The lawyer or authentication table is unavailable.")
    columns = {column["name"] for column in inspector.get_columns("lawyers")}
    required = {"id", "name", "source_lawyer_id", "auth_user_id", "is_demo"}
    if not required.issubset(columns):
        raise RuntimeError(
            "The lawyer table cannot safely link sample IDs to login accounts."
        )
    if not {"email", "role", "is_active", "password_hash"} <= {
        column["name"] for column in inspector.get_columns("auth_users")
    }:
        raise RuntimeError("The authentication schema does not support lawyer login.")
    return set(inspector.get_table_names())


def seed_lawyer_accounts(
    db: Session,
    csv_path: Path = SAMPLE_LAWYERS_CSV,
    credentials_path: Path = DEFAULT_CREDENTIALS_PATH,
) -> dict[str, int]:
    """Create/link development lawyer accounts without replacing existing credentials."""
    records = load_sample_lawyers(csv_path)
    if not records:
        raise ValueError("The lawyer dataset contains no records.")
    emails = _login_emails(records)
    credentials: list[dict[str, str]] = []
    counts = Counter()

    with db.begin():
        tables = _validate_profile_schema(db)
        source_ids = [record["source_lawyer_id"] for record in records]
        placeholders = ", ".join(f":source_id_{index}" for index in range(len(source_ids)))
        parameters = {
            f"source_id_{index}": source_id
            for index, source_id in enumerate(source_ids)
        }
        lock_clause = (
            " FOR UPDATE"
            if db.get_bind().dialect.name in {"mysql", "mariadb"}
            else ""
        )
        profiles = db.execute(
            text(
                "SELECT id, source_lawyer_id, name, auth_user_id, is_demo "
                "FROM lawyers "
                f"WHERE source_lawyer_id IN ({placeholders}){lock_clause}"
            ),
            parameters,
        ).mappings().all()
        profile_by_source_id = {
            row["source_lawyer_id"]: dict(row) for row in profiles
        }
        if set(profile_by_source_id) != set(source_ids):
            raise RuntimeError(
                "The database must contain exactly the 100 source lawyer profiles "
                "before seeding accounts."
            )

        auth_users = db.query(AuthUser).all()
        auth_by_email = {user.email.casefold(): user for user in auth_users}
        auth_by_id = {user.id: user for user in auth_users}
        linked_profile_ids = {
            row["auth_user_id"]: row["id"]
            for row in profiles
            if row["auth_user_id"] is not None
        }
        legacy_email_roles: dict[str, str] = {}
        if "users" in tables:
            legacy_email_roles = {
                row["email"].casefold(): row["role"]
                for row in db.execute(
                    text("SELECT email, role FROM users")
                ).mappings()
            }

        for record, email in zip(records, emails):
            source_id = record["source_lawyer_id"]
            profile = profile_by_source_id[source_id]
            if str(profile["name"]).strip() != record["name"].strip():
                raise RuntimeError(
                    f"Lawyer name does not match source ID {source_id}; "
                    "no account was created."
                )
            if not bool(profile["is_demo"]):
                raise RuntimeError(
                    f"Source profile {source_id} is not marked as demo data; "
                    "refusing to bulk-create a sample login."
                )

            existing_user = auth_by_email.get(email.casefold())
            password_matches = False
            if existing_user is not None:
                if existing_user.role != "lawyer" or not existing_user.is_active:
                    raise RuntimeError(
                        f"An inactive or non-lawyer account already uses the "
                        f"generated address for source profile {source_id}."
                    )
                if (
                    profile["auth_user_id"] is not None
                    and profile["auth_user_id"] != existing_user.id
                ):
                    raise RuntimeError(
                        f"Source profile {source_id} is linked to another account."
                    )
                other_profile = linked_profile_ids.get(existing_user.id)
                if other_profile is not None and other_profile != profile["id"]:
                    raise RuntimeError(
                        f"The generated account for {source_id} is linked to "
                        "another lawyer profile."
                    )
                password_matches = verify_password(
                    INITIAL_PASSWORD,
                    existing_user.password_hash,
                )
                if profile["auth_user_id"] is None:
                    profile["auth_user_id"] = existing_user.id
                    db.execute(
                        text(
                            "UPDATE lawyers SET auth_user_id = :user_id "
                            "WHERE id = :lawyer_id AND auth_user_id IS NULL"
                        ),
                        {
                            "user_id": existing_user.id,
                            "lawyer_id": profile["id"],
                        },
                    )
                    linked_profile_ids[existing_user.id] = profile["id"]
                status = (
                    "existing_initial_password_verified"
                    if password_matches
                    else "existing_password_not_changed"
                )
                counts["skipped"] += 1
            else:
                if email.casefold() in legacy_email_roles:
                    raise RuntimeError(
                        f"A legacy account already uses the generated address "
                        f"for source profile {source_id}; no credentials were changed."
                    )
                if profile["auth_user_id"] is not None:
                    linked_user = auth_by_id.get(profile["auth_user_id"])
                    if linked_user is None or linked_user.role != "lawyer":
                        raise RuntimeError(
                            f"Source profile {source_id} is linked to an "
                            "unsupported account."
                        )
                    raise RuntimeError(
                        f"Source profile {source_id} already has a different "
                        "lawyer login; it was not overwritten."
                    )

                user = AuthUser(
                    email=email,
                    full_name=record["name"],
                    password_hash=hash_password(INITIAL_PASSWORD),
                    role="lawyer",
                    is_active=True,
                )
                db.add(user)
                db.flush()
                db.execute(
                    text(
                        "UPDATE lawyers SET auth_user_id = :user_id "
                        "WHERE id = :lawyer_id AND auth_user_id IS NULL"
                    ),
                    {"user_id": user.id, "lawyer_id": profile["id"]},
                )
                profile["auth_user_id"] = user.id
                linked_profile_ids[user.id] = profile["id"]
                existing_user = user
                password_matches = verify_password(
                    INITIAL_PASSWORD,
                    user.password_hash,
                )
                if not password_matches:
                    raise RuntimeError(
                        f"Password verification failed for source profile {source_id}."
                    )
                status = "created"
                counts["created"] += 1

            credentials.append(
                {
                    "lawyer_id": source_id,
                    "lawyer_name": record["name"],
                    "email": email,
                    "initial_password": (
                        INITIAL_PASSWORD if password_matches else ""
                    ),
                    "account_status": status,
                }
            )
        counts["processed"] = len(records)

    credentials_path.parent.mkdir(parents=True, exist_ok=True)
    with credentials_path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(
            output,
            fieldnames=(
                "lawyer_id",
                "lawyer_name",
                "email",
                "initial_password",
                "account_status",
            ),
        )
        writer.writeheader()
        writer.writerows(credentials)
    return {
        "processed": counts["processed"],
        "created": counts["created"],
        "skipped": counts["skipped"],
    }


def _require_local_development_database() -> None:
    if os.getenv("APP_ENV", "").casefold() != "development":
        raise RuntimeError("Account seeding is permitted only with APP_ENV=development.")
    database_name = engine.url.database or ""
    if not database_name.casefold().endswith(("_dev", "_development")):
        raise RuntimeError("Account seeding requires a development database name.")
    if (engine.url.host or "").casefold() not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Account seeding is restricted to a local MySQL host.")
    if engine.dialect.name not in {"mysql", "mariadb"}:
        raise RuntimeError("Account seeding requires the configured local MySQL database.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed local development accounts for the 100 sample lawyer profiles."
    )
    parser.add_argument("--csv", type=Path, default=SAMPLE_LAWYERS_CSV)
    parser.add_argument(
        "--credentials-output",
        type=Path,
        default=DEFAULT_CREDENTIALS_PATH,
    )
    args = parser.parse_args()

    _require_local_development_database()
    with SessionLocal() as db:
        result = seed_lawyer_accounts(
            db,
            csv_path=args.csv,
            credentials_path=args.credentials_output,
        )
    print(
        "Lawyer account seed complete: "
        f"{result['processed']} profiles processed, "
        f"{result['created']} accounts created, "
        f"{result['skipped']} existing accounts preserved."
    )
    print(f"Development credentials saved to: {args.credentials_output}")


if __name__ == "__main__":
    main()
