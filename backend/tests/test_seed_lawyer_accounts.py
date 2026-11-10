import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.update(
    {
        "JWT_SECRET": "lawyer-account-test-secret-at-least-32-bytes",
        "AUTH_TOKEN_SECRET": "lawyer-account-auth-secret-at-least-32-bytes",
        "DB_HOST": "localhost",
        "DB_PORT": "3306",
        "DB_NAME": "legal_assistance_test",
        "DB_USER": "test",
        "DB_PASSWORD": "test",
        "DB_SSL_REQUIRED": "false",
    }
)

from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import verify_password
from app.lawyer import profile_routes
from app.models.auth_user import AuthUser
from app.scripts import seed_lawyer_accounts
from app.user.auth_routes import create_token


class SeedLawyerAccountsTests(unittest.TestCase):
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
                email VARCHAR(255) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                role VARCHAR(20) NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                full_name VARCHAR(150),
                phone VARCHAR(50),
                address VARCHAR(500),
                city VARCHAR(150),
                state VARCHAR(150),
                preferred_language VARCHAR(50) NOT NULL DEFAULT 'English',
                access_request_id INTEGER,
                google_subject VARCHAR(255),
                created_at DATETIME NOT NULL
            )
        """))
        self.session.execute(text("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                email VARCHAR(255) NOT NULL,
                role VARCHAR(30) NOT NULL
            )
        """))
        self.session.execute(text("""
            CREATE TABLE lawyers (
                id INTEGER PRIMARY KEY,
                source_lawyer_id VARCHAR(10) UNIQUE NOT NULL,
                name VARCHAR(150) NOT NULL,
                auth_user_id INTEGER UNIQUE,
                is_demo BOOLEAN NOT NULL DEFAULT 1
            )
        """))
        self.records = [
            {"source_lawyer_id": "L001", "name": "Duplicate Name"},
            {"source_lawyer_id": "L002", "name": "Duplicate Name"},
            {"source_lawyer_id": "L003", "name": "Unique Person"},
        ]
        self.session.execute(
            text("""
                INSERT INTO lawyers (id, source_lawyer_id, name, auth_user_id, is_demo)
                VALUES
                    (1, 'L001', 'Duplicate Name', NULL, 1),
                    (2, 'L002', 'Duplicate Name', NULL, 1),
                    (3, 'L003', 'Unique Person', NULL, 1)
            """)
        )
        self.session.commit()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def _seed(self):
        return seed_lawyer_accounts.seed_lawyer_accounts(
            self.session,
            credentials_path=Path(self.temp_dir.name) / "credentials.csv",
        )

    @patch(
        "app.scripts.seed_lawyer_accounts.load_sample_lawyers",
        autospec=True,
    )
    def test_creates_linked_accounts_and_duplicate_names_get_unique_emails(
        self,
        load_records,
    ):
        load_records.return_value = self.records
        result = self._seed()
        self.assertEqual(result, {"processed": 3, "created": 3, "skipped": 0})

        accounts = (
            self.session.query(AuthUser)
            .order_by(AuthUser.id)
            .all()
        )
        self.assertEqual(
            [account.email for account in accounts],
            [
                "duplicatename@gmail.com",
                "duplicatename2@gmail.com",
                "uniqueperson@gmail.com",
            ],
        )
        self.assertTrue(all(account.role == "lawyer" for account in accounts))
        self.assertTrue(all(account.is_active for account in accounts))
        self.assertTrue(
            all(
                verify_password("123#legal", account.password_hash)
                for account in accounts
            )
        )
        linked_rows = self.session.execute(
            text(
                "SELECT source_lawyer_id, name, auth_user_id, is_demo "
                "FROM lawyers ORDER BY id"
            )
        ).mappings().all()
        self.assertEqual(
            [row["auth_user_id"] for row in linked_rows],
            [account.id for account in accounts],
        )
        self.assertTrue(all(row["is_demo"] for row in linked_rows))
        self.assertEqual(
            [row["name"] for row in linked_rows],
            ["Duplicate Name", "Duplicate Name", "Unique Person"],
        )

    @patch(
        "app.scripts.seed_lawyer_accounts.load_sample_lawyers",
        autospec=True,
    )
    def test_rerun_skips_accounts_without_changing_passwords(
        self,
        load_records,
    ):
        load_records.return_value = self.records
        first = self._seed()
        hashes_before = {
            account.id: account.password_hash
            for account in self.session.query(AuthUser).all()
        }
        self.session.rollback()
        second = self._seed()
        self.assertEqual(first["created"], 3)
        self.assertEqual(second, {"processed": 3, "created": 0, "skipped": 3})
        self.assertEqual(
            hashes_before,
            {
                account.id: account.password_hash
                for account in self.session.query(AuthUser).all()
            },
        )
        credential_file = Path(self.temp_dir.name) / "credentials.csv"
        with credential_file.open(encoding="utf-8", newline="") as source:
            credentials = list(csv.DictReader(source))
        self.assertEqual(len(credentials), 3)
        self.assertTrue(
            all(
                row["initial_password"] == "123#legal"
                and row["account_status"] == "existing_initial_password_verified"
                for row in credentials
            )
        )

    @patch(
        "app.scripts.seed_lawyer_accounts.load_sample_lawyers",
        autospec=True,
    )
    def test_sample_account_authenticates_and_resolves_its_linked_profile(
        self,
        load_records,
    ):
        load_records.return_value = self.records
        self._seed()
        account = self.session.query(AuthUser).filter_by(
            email="duplicatename@gmail.com"
        ).one()
        token = create_token(account.id, "lawyer", account_source="auth_users")
        identity = profile_routes.get_linked_lawyer(
            credentials=HTTPAuthorizationCredentials(
                scheme="Bearer",
                credentials=token,
            ),
            db=self.session,
        )
        self.assertEqual(identity["user_id"], account.id)
        self.assertEqual(identity["lawyer_id"], 1)

    @patch(
        "app.scripts.seed_lawyer_accounts.load_sample_lawyers",
        autospec=True,
    )
    def test_rejects_email_conflicts_without_overwriting_other_accounts(
        self,
        load_records,
    ):
        load_records.return_value = self.records
        self.session.execute(
            text("""
                INSERT INTO users (id, email, role)
                VALUES (1, 'duplicatename@gmail.com', 'public_user')
            """)
        )
        self.session.commit()
        with self.assertRaisesRegex(RuntimeError, "legacy account already uses"):
            self._seed()
        self.assertEqual(self.session.query(AuthUser).count(), 0)
        self.assertEqual(
            self.session.execute(
                text("SELECT auth_user_id FROM lawyers WHERE id = 1")
            ).scalar_one(),
            None,
        )


if __name__ == "__main__":
    unittest.main()
