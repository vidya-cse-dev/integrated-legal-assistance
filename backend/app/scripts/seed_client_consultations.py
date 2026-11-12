from __future__ import annotations

import argparse
import csv
import os
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from pwdlib import PasswordHash
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.db.database import SessionLocal, engine
from app.models.auth_user import AuthUser

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CREDENTIALS_PATH = PROJECT_ROOT / "client_login_credentials.csv"
INITIAL_PASSWORD = "123#legal"
EMAIL_DOMAIN = "gmail.com"
EXPECTED_ACTIVE_LAWYERS = 108

CLIENT_FIRST_NAMES = (
    "Aarav",
    "Aditi",
    "Aishwarya",
    "Ananya",
    "Arjun",
    "Diya",
    "Ishaan",
    "Kavya",
    "Meera",
    "Neel",
    "Riya",
    "Vihaan",
)
CLIENT_LAST_NAMES = (
    "Bansal",
    "Chawla",
    "Deshmukh",
    "Gokhale",
    "Iyer",
    "Joshi",
    "Kulkarni",
    "Menon",
    "Nair",
)


def _client_identity(lawyer_id: int) -> tuple[str, str]:
    index = lawyer_id - 1
    if index < 0 or index >= len(CLIENT_FIRST_NAMES) * len(CLIENT_LAST_NAMES):
        raise RuntimeError(
            f"Lawyer ID {lawyer_id} is outside the configured client identity range."
        )
    first_name = CLIENT_FIRST_NAMES[index // len(CLIENT_LAST_NAMES)]
    last_name = CLIENT_LAST_NAMES[index % len(CLIENT_LAST_NAMES)]
    full_name = f"Client {first_name} {last_name}"
    email = f"client{first_name}{last_name}@{EMAIL_DOMAIN}".casefold()
    return full_name, email


def _validate_schema(db: Session) -> None:
    inspector = inspect(db.get_bind())
    required_columns = {
        "auth_users": {"email"},
        "users": {
            "id",
            "full_name",
            "email",
            "password_hash",
            "role",
            "is_active",
            "created_at",
        },
        "lawyers": {"id", "name", "specialization", "is_active"},
        "consultation_requests": {
            "user_id",
            "lawyer_id",
            "subject",
            "description",
            "contact_name",
            "contact_email",
            "contact_phone",
            "requested_date",
            "status",
            "created_at",
        },
    }
    tables = set(inspector.get_table_names())
    for table, expected_columns in required_columns.items():
        if table not in tables:
            raise RuntimeError(f"The required {table} table is unavailable.")
        actual_columns = {column["name"] for column in inspector.get_columns(table)}
        if not expected_columns.issubset(actual_columns):
            raise RuntimeError(f"The {table} table does not support safe seeding.")
def seed_client_consultations(
    db: Session,
    credentials_path: Path = DEFAULT_CREDENTIALS_PATH,
    expected_lawyer_count: int | None = None,
) -> dict[str, int]:
    """Create local-development client accounts and linked consultation records."""
    counts: Counter[str] = Counter()
    credentials: list[dict[str, str]] = []
    password_hasher = PasswordHash.recommended()

    with db.begin():
        _validate_schema(db)
        lawyers = db.execute(
            text("""
                SELECT id, name, specialization
                FROM lawyers
                WHERE is_active = 1
                ORDER BY id
            """)
        ).mappings().all()
        if expected_lawyer_count is not None and len(lawyers) != expected_lawyer_count:
            raise RuntimeError(
                f"Expected exactly {expected_lawyer_count} active lawyer profiles; "
                f"found {len(lawyers)}."
            )
        if not lawyers:
            raise RuntimeError("No active lawyer profiles are available.")

        auth_users = {
            user.email.casefold(): user
            for user in db.query(AuthUser).all()
        }
        legacy_users = {
            str(row["email"]).casefold(): dict(row)
            for row in db.execute(
                text("""
                    SELECT id, full_name, email, password_hash, role, is_active
                    FROM users
                """)
            ).mappings()
        }

        for lawyer in lawyers:
            lawyer_id = int(lawyer["id"])
            lawyer_name = str(lawyer["name"]).strip()
            specialization = str(lawyer["specialization"]).strip()
            if not lawyer_name or not specialization:
                raise RuntimeError(
                    f"Lawyer profile {lawyer_id} is missing a name or specialization."
                )

            client_name, email = _client_identity(lawyer_id)
            auth_user = auth_users.get(email)
            if auth_user is None:
                auth_user = AuthUser(
                    email=email,
                    full_name=client_name,
                    password_hash=hash_password(INITIAL_PASSWORD),
                    role="public_user",
                    is_active=True,
                )
                db.add(auth_user)
                db.flush()
                auth_users[email] = auth_user
                counts["auth_users_created"] += 1
            else:
                if (
                    auth_user.role != "public_user"
                    or not auth_user.is_active
                    or auth_user.full_name != client_name
                ):
                    raise RuntimeError(
                        f"The generated authentication account {email} is "
                        "inactive or belongs to a different account."
                    )
                if not verify_password(INITIAL_PASSWORD, auth_user.password_hash):
                    raise RuntimeError(
                        f"The existing authentication account {email} has a "
                        "different password; it was not changed."
                    )
                counts["auth_users_existing"] += 1

            user = legacy_users.get(email)
            if user is None:
                result = db.execute(
                    text("""
                        INSERT INTO users
                            (full_name, email, password_hash, role, is_active, created_at)
                        VALUES
                            (:full_name, :email, :password_hash, 'public_user', 1, :created_at)
                    """),
                    {
                        "full_name": client_name,
                        "email": email,
                        "password_hash": password_hasher.hash(INITIAL_PASSWORD),
                        "created_at": datetime.now(),
                    },
                )
                user_id = int(result.lastrowid)
                legacy_users[email] = {
                    "id": user_id,
                    "full_name": client_name,
                    "email": email,
                    "role": "public_user",
                    "is_active": 1,
                }
                counts["users_created"] += 1
            else:
                if user["role"] != "public_user" or not user["is_active"]:
                    raise RuntimeError(
                        f"The generated client account {email} is inactive or "
                        "has a different role."
                    )
                if user["full_name"] != client_name:
                    raise RuntimeError(
                        f"The generated client address {email} is already used "
                        "by a different account."
                    )
                if not password_hasher.verify(
                    INITIAL_PASSWORD, user["password_hash"]
                ):
                    raise RuntimeError(
                        f"The existing client account {email} has a different "
                        "password; it was not changed."
                    )
                user_id = int(user["id"])
                counts["users_existing"] += 1

            created_at = datetime.now()
            requests = (
                (
                    "Pending",
                    f"Consultation request - {specialization}",
                    f"I am seeking an initial consultation about a {specialization} "
                    "matter. Please advise me on the next steps.",
                    "pending_requests_created",
                    "pending_requests_existing",
                ),
                (
                    "Accepted",
                    f"Active consultation - {specialization}",
                    f"I am seeking ongoing assistance with a {specialization} "
                    "matter. Please help me understand the next steps.",
                    "accepted_cases_created",
                    "accepted_cases_existing",
                ),
            )
            for status, subject, description, created_key, existing_key in requests:
                existing_request = db.execute(
                    text("""
                        SELECT id
                        FROM consultation_requests
                        WHERE lawyer_id = :lawyer_id
                          AND user_id = :user_id
                          AND LOWER(contact_email) = :email
                          AND subject = :subject
                        LIMIT 1
                    """),
                    {
                        "lawyer_id": lawyer_id,
                        "user_id": user_id,
                        "email": email,
                        "subject": subject,
                    },
                ).first()
                if existing_request is not None:
                    counts[existing_key] += 1
                    continue

                db.execute(
                    text("""
                        INSERT INTO consultation_requests
                            (user_id, lawyer_id, subject, description, contact_name,
                             contact_email, contact_phone, requested_date, status,
                             created_at)
                        VALUES
                            (:user_id, :lawyer_id, :subject, :description, :contact_name,
                             :contact_email, :contact_phone, :requested_date, :status,
                             :created_at)
                    """),
                    {
                        "user_id": user_id,
                        "lawyer_id": lawyer_id,
                        "subject": subject,
                        "description": description,
                        "contact_name": client_name,
                        "contact_email": email,
                        "contact_phone": f"90000{lawyer_id:05d}",
                        "requested_date": created_at + timedelta(days=3),
                        "status": status,
                        "created_at": created_at,
                    },
                )
                counts[created_key] += 1

            credentials.append(
                {
                    "lawyer_id": str(lawyer_id),
                    "lawyer_name": lawyer_name,
                    "client_name": client_name,
                    "email": email,
                    "password": INITIAL_PASSWORD,
                }
            )

        counts["lawyers_processed"] = len(lawyers)

    credentials_path.parent.mkdir(parents=True, exist_ok=True)
    with credentials_path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(
            output,
            fieldnames=(
                "lawyer_id",
                "lawyer_name",
                "client_name",
                "email",
                "password",
            ),
        )
        writer.writeheader()
        writer.writerows(credentials)
    return dict(counts)


def _require_local_development_database() -> None:
    if os.getenv("APP_ENV", "").casefold() != "development":
        raise RuntimeError(
            "Client and consultation seeding is permitted only with "
            "APP_ENV=development."
        )
    database_name = engine.url.database or ""
    if not database_name.casefold().endswith(("_dev", "_development")):
        raise RuntimeError("Seeding requires a development database name.")
    if (engine.url.host or "").casefold() not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Seeding is restricted to a local MySQL host.")
    if engine.dialect.name not in {"mysql", "mariadb"}:
        raise RuntimeError("Seeding requires the configured local MySQL database.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed client accounts and consultations for active lawyers."
    )
    parser.add_argument(
        "--credentials-output",
        type=Path,
        default=DEFAULT_CREDENTIALS_PATH,
    )
    args = parser.parse_args()

    _require_local_development_database()
    with SessionLocal() as db:
        result = seed_client_consultations(
            db,
            credentials_path=args.credentials_output,
            expected_lawyer_count=EXPECTED_ACTIVE_LAWYERS,
        )
    print(
        "Client and consultation seed complete: "
        f"{result['lawyers_processed']} lawyers processed, "
        f"{result.get('auth_users_created', 0)} login accounts created, "
        f"{result.get('users_created', 0)} legacy user rows created, "
        f"{result.get('pending_requests_created', 0)} pending requests created, "
        f"{result.get('accepted_cases_created', 0)} accepted cases created."
    )
    print(f"Development credentials saved to: {args.credentials_output}")


if __name__ == "__main__":
    main()
