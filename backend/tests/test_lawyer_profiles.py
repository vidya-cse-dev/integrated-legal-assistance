import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.update(
    {
        "JWT_SECRET": "lawyer-profile-test-secret-at-least-32-bytes",
        "AUTH_TOKEN_SECRET": "lawyer-profile-auth-secret-at-least-32-bytes",
        "DB_HOST": "localhost",
        "DB_PORT": "3306",
        "DB_NAME": "legal_assistance_test",
        "DB_USER": "test",
        "DB_PASSWORD": "test",
        "DB_SSL_REQUIRED": "false",
    }
)

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models.auth_user import AuthUser
from app.models.court_access_request import CourtAccessRequest
from app.user.auth_routes import create_token
from app.lawyer import profile_routes


class LawyerProfileTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.session = self.Session()
        self.session.execute(text("""
            CREATE TABLE lawyers (
                id INTEGER PRIMARY KEY,
                name VARCHAR(150) NOT NULL,
                specialization VARCHAR(100) NOT NULL,
                experience INTEGER NOT NULL,
                location VARCHAR(100) NOT NULL,
                languages VARCHAR(255) NOT NULL,
                consultation_fee NUMERIC NOT NULL DEFAULT 0,
                description TEXT NOT NULL DEFAULT '',
                availability VARCHAR(20) NOT NULL DEFAULT 'Available',
                is_active BOOLEAN NOT NULL DEFAULT 1,
                is_demo BOOLEAN NOT NULL DEFAULT 0,
                auth_user_id INTEGER UNIQUE,
                profile_photo_filename VARCHAR(255)
            )
        """))
        self.session.execute(text("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                full_name VARCHAR(150) NOT NULL,
                email VARCHAR(255) NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                role VARCHAR(30) NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL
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
                status VARCHAR(30) NOT NULL DEFAULT 'Pending',
                created_at DATETIME NOT NULL
            )
        """))
        self.lawyer_account = AuthUser(
            email="lawyer@example.com",
            full_name="Lawyer Account",
            password_hash=hash_password("lawyer-password-long"),
            role="lawyer",
            is_active=True,
        )
        self.second_lawyer_account = AuthUser(
            email="second@example.com",
            full_name="Second Lawyer",
            password_hash=hash_password("lawyer-password-long"),
            role="lawyer",
            is_active=True,
        )
        self.admin = AuthUser(
            email="admin@example.com",
            password_hash=hash_password("admin-password-long"),
            role="admin",
            is_active=True,
        )
        self.session.add_all([
            self.lawyer_account,
            self.second_lawyer_account,
            self.admin,
        ])
        self.session.flush()
        self.session.execute(text("""
            INSERT INTO lawyers
                (id, name, specialization, experience, location, languages,
                 is_active, is_demo, auth_user_id)
            VALUES
                (10, 'Asha Advocate', 'Family Law', 8, 'Bengaluru', 'English, Kannada', 1, 0, :user_id),
                (11, 'Unlinked Advocate', 'Property Law', 5, 'Mysuru', 'English', 1, 0, NULL)
        """), {"user_id": self.lawyer_account.id})
        self.session.commit()

        def override_get_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)
        self.lawyer_headers = {
            "Authorization": f"Bearer {create_token(self.lawyer_account.id, 'lawyer', 'auth_users')}"
        }
        self.second_lawyer_headers = {
            "Authorization": f"Bearer {create_token(self.second_lawyer_account.id, 'lawyer', 'auth_users')}"
        }
        self.admin_headers = {
            "Authorization": f"Bearer {create_access_token(self.admin)}"
        }
        self.photo_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.photo_dir.cleanup)
        self.photo_dir_patch = patch.object(
            profile_routes, "PHOTO_DIR", Path(self.photo_dir.name)
        )
        self.photo_dir_patch.start()
        self.addCleanup(self.photo_dir_patch.stop)
        self.customer_headers = {
            "Authorization": f"Bearer {create_token(1000, 'public_user', 'users')}"
        }

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def test_linked_lawyer_can_update_profile_and_upload_public_photo(self):
        profile_response = self.client.get(
            "/api/v1/lawyer/profile", headers=self.lawyer_headers
        )
        self.assertEqual(profile_response.status_code, 200)
        self.assertEqual(profile_response.json()["name"], "Asha Advocate")

        update_response = self.client.put(
            "/api/v1/lawyer/profile",
            headers=self.lawyer_headers,
            json={
                "name": "Asha Rao",
                "specialization": "Family Law",
                "experience": 9,
                "location": "Bengaluru",
                "languages": "English, Kannada",
                "availability": "Busy",
                "consultation_fee": "1250.50",
            },
        )
        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(
            self.client.get("/api/v1/lawyer/profile", headers=self.lawyer_headers).json()["availability"],
            "Busy",
        )
        self.assertEqual(
            float(self.client.get("/api/v1/lawyer/profile", headers=self.lawyer_headers).json()["consultation_fee"]),
            1250.5,
        )

        photo_response = self.client.put(
            "/api/v1/lawyer/profile/photo",
            headers=self.lawyer_headers,
            files={"file": ("portrait.png", b"\x89PNG\r\n\x1a\nphoto-bytes", "image/png")},
        )
        self.assertEqual(photo_response.status_code, 200)
        self.assertEqual(
            photo_response.json()["photo_url"], "/api/v1/lawyers/10/photo"
        )

        public_photo = self.client.get("/api/v1/lawyers/10/photo")
        self.assertEqual(public_photo.status_code, 200)
        self.assertEqual(public_photo.content, b"\x89PNG\r\n\x1a\nphoto-bytes")

        directory = self.client.get("/api/v1/lawyers/directory")
        self.assertEqual(directory.status_code, 200)
        directory_lawyer = directory.json()["lawyers"][0]
        self.assertEqual(directory_lawyer["name"], "Asha Rao")
        self.assertEqual(directory_lawyer["photo_url"], "/api/v1/lawyers/10/photo")
        self.assertEqual(float(directory_lawyer["consultation_fee"]), 1250.5)

    def test_unlinked_lawyer_can_create_directory_profile(self):
        response = self.client.get(
            "/api/v1/lawyer/profile", headers=self.second_lawyer_headers
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], None)

        saved = self.client.put(
            "/api/v1/lawyer/profile",
            headers=self.second_lawyer_headers,
            json={
                "name": "Second Advocate",
                "specialization": "Property Law",
                "experience": 5,
                "location": "Mysuru",
                "languages": "English",
                "consultation_fee": "750.00",
            },
        )
        self.assertEqual(saved.status_code, 200)
        profile = self.client.get(
            "/api/v1/lawyer/profile", headers=self.second_lawyer_headers
        )
        self.assertEqual(profile.json()["id"], saved.json()["lawyer_id"])

    def test_only_admin_can_link_lawyer_accounts(self):
        forbidden = self.client.put(
            "/admin/lawyer-profiles/11",
            headers={
                "Authorization": f"Bearer {create_access_token(self.lawyer_account)}"
            },
            json={"auth_user_id": self.second_lawyer_account.id},
        )
        self.assertEqual(forbidden.status_code, 403)

        linked = self.client.put(
            "/admin/lawyer-profiles/11",
            headers=self.admin_headers,
            json={"auth_user_id": self.second_lawyer_account.id},
        )
        self.assertEqual(linked.status_code, 200)

        duplicate = self.client.put(
            "/admin/lawyer-profiles/10",
            headers=self.admin_headers,
            json={"auth_user_id": self.second_lawyer_account.id},
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_customer_request_is_persisted_and_lawyer_decision_is_visible(self):
        self.session.execute(text("""
            INSERT INTO users
                (id, full_name, email, password_hash, role, is_active, created_at)
            VALUES
                (1000, 'Client One', 'client@example.com', 'test-hash', 'public_user', 1, '2026-11-02')
        """))
        self.session.commit()

        submitted = self.client.post(
            "/api/v1/consultations",
            headers=self.customer_headers,
            json={
                "lawyer_id": 10,
                "subject": "Family Law: custody consultation",
                "description": "I need help understanding my options.",
                "contact_name": "Client One",
                "contact_email": "client@example.com",
                "contact_phone": "+1 555 010 4444",
                "requested_date": "2026-11-10T12:00:00",
            },
        )
        self.assertEqual(submitted.status_code, 201)
        request_id = submitted.json()["consultation_id"]

        inbox = self.client.get(
            "/api/v1/lawyer/consultations", headers=self.lawyer_headers
        )
        self.assertEqual(inbox.status_code, 200)
        self.assertEqual(inbox.json()["consultations"][0]["id"], request_id)

        accepted = self.client.patch(
            f"/api/v1/lawyer/consultations/{request_id}",
            headers=self.lawyer_headers,
            json={"status": "Accepted"},
        )
        self.assertEqual(accepted.status_code, 200)

        customer_view = self.client.get(
            "/api/v1/consultations/my", headers=self.customer_headers
        )
        self.assertEqual(customer_view.status_code, 200)
        self.assertEqual(customer_view.json()["count"], 1)
        self.assertEqual(customer_view.json()["consultations"][0]["status"], "Accepted")

        completed = self.client.patch(
            f"/api/v1/lawyer/consultations/{request_id}",
            headers=self.lawyer_headers,
            json={"status": "Completed"},
        )
        self.assertEqual(completed.status_code, 200)
        customer_view = self.client.get(
            "/api/v1/consultations/my", headers=self.customer_headers
        )
        self.assertEqual(customer_view.json()["consultations"][0]["status"], "Completed")

        repeated_update = self.client.patch(
            f"/api/v1/lawyer/consultations/{request_id}",
            headers=self.lawyer_headers,
            json={"status": "Rejected"},
        )
        self.assertEqual(repeated_update.status_code, 409)

    def test_public_and_lawyer_accounts_register_and_log_in(self):
        for role, email in (
            ("public_user", "new-customer@example.com"),
            ("lawyer", "new-lawyer@example.com"),
        ):
            registration = self.client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": f"New {role}",
                    "email": email,
                    "password": "valid-password-123",
                    "role": role,
                },
            )
            self.assertEqual(registration.status_code, 201)
            self.assertEqual(registration.json()["user"]["role"], role)

            login = self.client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "valid-password-123"},
            )
            self.assertEqual(login.status_code, 200)
            self.assertEqual(login.json()["user"]["role"], role)
            self.assertTrue(login.json()["access_token"])

    def test_auth_users_public_session_uses_matching_legacy_consultation_id(self):
        account = AuthUser(
            email="mapped-customer@example.com",
            full_name="Mapped Customer",
            password_hash=hash_password("mapped-customer-password"),
            role="public_user",
            is_active=True,
        )
        self.session.add(account)
        self.session.flush()
        self.session.execute(text("""
            INSERT INTO users
                (id, full_name, email, password_hash, role, is_active, created_at)
            VALUES
                (1001, 'Mapped Customer', 'mapped-customer@example.com', 'legacy-hash', 'public_user', 1, '2026-11-02')
        """))
        self.session.commit()
        headers = {
            "Authorization": f"Bearer {create_token(account.id, 'public_user', 'auth_users')}"
        }

        submitted = self.client.post(
            "/api/v1/consultations",
            headers=headers,
            json={
                "lawyer_id": 10,
                "subject": "Family Law: consultation",
                "description": "Please contact me about this matter.",
                "contact_name": "Mapped Customer",
                "contact_email": "mapped-customer@example.com",
                "contact_phone": "+1 555 010 4555",
                "requested_date": "2026-11-10T12:00:00",
            },
        )
        self.assertEqual(submitted.status_code, 201)
        stored_user_id = self.session.execute(
            text("SELECT user_id FROM consultation_requests WHERE id = :id"),
            {"id": submitted.json()["consultation_id"]},
        ).scalar_one()
        self.assertEqual(stored_user_id, 1001)

        customer_view = self.client.get("/api/v1/consultations/my", headers=headers)
        self.assertEqual(customer_view.status_code, 200)
        self.assertEqual(customer_view.json()["count"], 1)


if __name__ == "__main__":
    unittest.main()