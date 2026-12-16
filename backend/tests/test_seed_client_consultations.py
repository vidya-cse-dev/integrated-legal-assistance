import csv
import os
import tempfile
import unittest
from pathlib import Path

os.environ.update(
    {
        "JWT_SECRET": "client-seed-test-secret-at-least-32-bytes",
        "AUTH_TOKEN_SECRET": "client-seed-auth-secret-at-least-32-bytes",
        "DB_HOST": "localhost",
        "DB_PORT": "3306",
        "DB_NAME": "legal_assistance_test",
        "DB_USER": "test",
        "DB_PASSWORD": "test",
        "DB_SSL_REQUIRED": "false",
    }
)

from fastapi.security import HTTPAuthorizationCredentials
from pwdlib import PasswordHash
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import verify_password
from app.scripts.seed_client_consultations import (
    INITIAL_PASSWORD,
    seed_client_consultations,
)
from app.user.auth_routes import LoginRequest, login
from app.user.consultation_routes import get_my_consultation_count


class SeedClientConsultationsTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.Session = sessionmaker(bind=self.engine)
        self.session = self.Session()
        self.session.execute(text("""
            CREATE TABLE auth_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name VARCHAR(150),
                email VARCHAR(255) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                role VARCHAR(20) NOT NULL,
                phone VARCHAR(50),
                address VARCHAR(500),
                city VARCHAR(150),
                state VARCHAR(150),
                preferred_language VARCHAR(50) NOT NULL DEFAULT 'English',
                access_request_id INTEGER,
                google_subject VARCHAR(255),
                is_active BOOLEAN NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL
            )
        """))
        self.session.execute(text("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name VARCHAR(150) NOT NULL,
                email VARCHAR(255) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                role VARCHAR(30) NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL
            )
        """))
        self.session.execute(text("""
            CREATE TABLE lawyers (
                id INTEGER PRIMARY KEY,
                name VARCHAR(150) NOT NULL,
                specialization VARCHAR(100) NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT 1
            )
        """))
        self.session.execute(text("""
            CREATE TABLE consultation_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                lawyer_id INTEGER,
                subject VARCHAR(200) NOT NULL,
                description TEXT NOT NULL,
                contact_name VARCHAR(150) NOT NULL,
                contact_email VARCHAR(255) NOT NULL,
                contact_phone VARCHAR(50) NOT NULL,
                requested_date DATETIME NOT NULL,
                status VARCHAR(30) NOT NULL,
                created_at DATETIME NOT NULL
            )
        """))
        self.session.execute(text("""
            CREATE TABLE lawyer_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                consultation_id INTEGER NOT NULL UNIQUE,
                lawyer_id INTEGER NOT NULL,
                reviewer_user_id INTEGER NOT NULL,
                rating INTEGER NOT NULL,
                comment TEXT,
                created_at DATETIME NOT NULL
            )
        """))
        self.session.execute(text("""
            INSERT INTO lawyers (id, name, specialization, is_active)
            VALUES
                (1, 'Lawyer One', 'Family Law', 1),
                (2, 'Lawyer Two', 'Property Law', 1),
                (3, 'Inactive Lawyer', 'Criminal Law', 0)
        """))
        self.session.commit()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def _seed(self, expected_lawyer_count=None):
        return seed_client_consultations(
            self.session,
            credentials_path=Path(self.temp_dir.name) / "credentials.csv",
            expected_lawyer_count=expected_lawyer_count,
        )

    def test_creates_one_user_pending_request_and_accepted_case_per_active_lawyer(self):
        result = self._seed(expected_lawyer_count=2)
        self.assertEqual(
            result,
            {
                "users_created": 2,
                "auth_users_created": 2,
                "pending_requests_created": 2,
                "accepted_cases_created": 2,
                "lawyers_processed": 2,
            },
        )
        self.assertEqual(
            self.session.execute(
                text("SELECT COUNT(*) FROM users WHERE role = 'public_user'")
            ).scalar_one(),
            2,
        )
        self.assertEqual(
            self.session.execute(
                text("""
                    SELECT status, COUNT(*)
                    FROM consultation_requests
                    GROUP BY status
                    ORDER BY status
                """)
            ).all(),
            [("Accepted", 2), ("Pending", 2)],
        )
        account = self.session.execute(
            text("SELECT email, password_hash FROM users WHERE id = 1")
        ).mappings().one()
        self.assertEqual(account["email"], "clientaaravbansal@gmail.com")
        self.assertTrue(
            PasswordHash.recommended().verify(
                INITIAL_PASSWORD, account["password_hash"]
            )
        )
        auth_account = self.session.execute(
            text("SELECT password_hash FROM auth_users WHERE email = :email"),
            {"email": account["email"]},
        ).mappings().one()
        self.assertTrue(verify_password(INITIAL_PASSWORD, auth_account["password_hash"]))
        with (Path(self.temp_dir.name) / "credentials.csv").open(
            encoding="utf-8", newline=""
        ) as source:
            credentials = list(csv.DictReader(source))
        self.assertEqual(len(credentials), 2)
        self.assertEqual(credentials[0]["password"], INITIAL_PASSWORD)

    def test_seeded_client_can_log_in_and_load_linked_consultations(self):
        self._seed()
        self.session.commit()
        authenticated = login(
            LoginRequest(email="clientaaravbansal@gmail.com", password=INITIAL_PASSWORD),
            self.session,
        )
        response = get_my_consultation_count(
            HTTPAuthorizationCredentials(
                scheme="Bearer",
                credentials=authenticated["access_token"],
            ),
            self.session,
        )
        self.assertEqual(response["count"], 2)
        self.assertEqual(
            {request["status"] for request in response["consultations"]},
            {"Pending", "Accepted"},
        )

    def test_rerun_does_not_duplicate_users_or_consultations(self):
        first = self._seed()
        self.session.commit()
        second = self._seed()
        self.assertEqual(first["users_created"], 2)
        self.assertEqual(first["auth_users_created"], 2)
        self.assertEqual(second["users_existing"], 2)
        self.assertEqual(second["auth_users_existing"], 2)
        self.assertEqual(second["pending_requests_existing"], 2)
        self.assertEqual(second["accepted_cases_existing"], 2)
        self.assertEqual(
            self.session.execute(text("SELECT COUNT(*) FROM users")).scalar_one(),
            2,
        )
        self.assertEqual(
            self.session.execute(
                text("SELECT COUNT(*) FROM consultation_requests")
            ).scalar_one(),
            4,
        )

    def test_refuses_auth_account_email_conflict_without_seeding(self):
        self.session.execute(
            text("""
                INSERT INTO auth_users
                    (full_name, email, password_hash, role, created_at)
                VALUES
                    ('Different User', :email, 'invalid-hash', 'lawyer', CURRENT_TIMESTAMP)
            """),
            {"email": "clientaaravbansal@gmail.com"},
        )
        self.session.commit()
        with self.assertRaisesRegex(RuntimeError, "different account"):
            self._seed()
        self.assertEqual(
            self.session.execute(text("SELECT COUNT(*) FROM users")).scalar_one(),
            0,
        )
        self.assertEqual(
            self.session.execute(
                text("SELECT COUNT(*) FROM consultation_requests")
            ).scalar_one(),
            0,
        )

    def test_checks_expected_lawyer_count_before_creating_records(self):
        with self.assertRaisesRegex(RuntimeError, "Expected exactly 3"):
            self._seed(expected_lawyer_count=3)
        self.assertEqual(
            self.session.execute(text("SELECT COUNT(*) FROM users")).scalar_one(),
            0,
        )


if __name__ == "__main__":
    unittest.main()
