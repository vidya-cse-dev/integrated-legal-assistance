import json
import os
import tempfile
import unittest
import csv
from datetime import date, timedelta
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
from openpyxl import Workbook
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models.auth_user import AuthUser
from app.models.court_access_request import CourtAccessRequest
from app.models.dataset_upload import DatasetUpload
from app.models.uploaded_case_status import UploadedCaseStatus
from app.scripts.migrate_lawyer_feedback import migrate_lawyer_feedback
from app.user.auth_routes import create_token
from app.lawyer import case_import, photo_storage, profile_routes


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
                profile_photo_filename VARCHAR(255),
                source_lawyer_id VARCHAR(10) UNIQUE,
                practice_level VARCHAR(16) NOT NULL DEFAULT 'licensed',
                supervisor_name VARCHAR(150)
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
                (11, 'Unlinked Advocate', 'Property Law', 5, 'Mysuru', 'English', 1, 0, NULL),
                (12, 'Legacy Demo Profile', 'Criminal Law', 4, 'Ballari', 'Kannada', 1, 1, NULL)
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
            photo_storage, "PHOTO_DIR", Path(self.photo_dir.name)
        )
        self.photo_dir_patch.start()
        self.addCleanup(self.photo_dir_patch.stop)
        self.case_dataset_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.case_dataset_dir.cleanup)
        self.case_dataset_dir_patch = patch.object(
            case_import,
            "UPLOAD_DIR",
            Path(self.case_dataset_dir.name),
        )
        self.case_dataset_dir_patch.start()
        self.addCleanup(self.case_dataset_dir_patch.stop)
        self.customer_headers = {
            "Authorization": f"Bearer {create_token(1000, 'public_user', 'users')}"
        }

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def _add_assigned_case_history(self, lawyer_user_id, key_prefix, count=12):
        dataset = DatasetUpload(
            filename=f"{key_prefix}.csv",
            stored_filename=f"{key_prefix}.csv",
            uploaded_by="admin@example.com",
            uploaded_by_id=self.admin.id,
            source_type="court_cases",
            validation_status="valid",
            approval_status="approved",
            validation_report='{"dataset_type":"court_cases","invalid_rows":0}',
        )
        self.session.add(dataset)
        self.session.flush()
        for index in range(count):
            filing_date = date(2020, 1, 1) + timedelta(days=index * 35)
            self.session.add(
                UploadedCaseStatus(
                    dataset_id=dataset.id,
                    case_number=f"{key_prefix}-{index}",
                    case_key=str(index),
                    title=f"{key_prefix} case {index}",
                    case_type="Family" if index % 2 == 0 else "Criminal",
                    court_name="North Court" if index % 3 else "South Court",
                    filing_date=filing_date,
                    status="closed",
                    decision_date=filing_date + timedelta(days=30 + index),
                    lawyer_user_id=lawyer_user_id,
                    updated_by_id=self.admin.id,
                )
            )
        self.session.commit()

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
        self.assertIsNone(photo_response.json()["photo_attribution"])

        public_photo = self.client.get("/api/v1/lawyers/10/photo")
        self.assertEqual(public_photo.status_code, 200)
        self.assertEqual(public_photo.content, b"\x89PNG\r\n\x1a\nphoto-bytes")
        self.assertTrue(public_photo.headers["content-type"].startswith("image/png"))

        with patch.object(
            profile_routes,
            "get_photo_stream",
            return_value=iter([b"\x89PNG\r\n\x1a\n", b"cloud-photo"]),
        ):
            blob_photo = self.client.get("/api/v1/lawyers/10/photo")
        self.assertEqual(blob_photo.status_code, 200)
        self.assertEqual(blob_photo.content, b"\x89PNG\r\n\x1a\ncloud-photo")
        self.assertTrue(blob_photo.headers["content-type"].startswith("image/png"))
        with patch.object(profile_routes, "get_photo_stream", return_value=None):
            missing_photo = self.client.get("/api/v1/lawyers/10/photo")
        self.assertEqual(missing_photo.status_code, 404)

        directory = self.client.get("/api/v1/lawyers/directory")
        self.assertEqual(directory.status_code, 200)
        directory_lawyer = directory.json()["lawyers"][0]
        self.assertEqual(directory_lawyer["name"], "Asha Rao")
        self.assertEqual(directory_lawyer["photo_url"], "/api/v1/lawyers/10/photo")
        self.assertIsNone(directory_lawyer["photo_attribution"])
        self.assertEqual(float(directory_lawyer["consultation_fee"]), 1250.5)

        self.session.execute(
            text(
                "UPDATE lawyers SET profile_photo_filename = "
                "'generated-10-demo.webp' WHERE id = 10"
            )
        )
        self.session.commit()
        generated_profile = self.client.get(
            "/api/v1/lawyer/profile", headers=self.lawyer_headers
        ).json()
        self.assertEqual(generated_profile["photo_attribution"], "Generated Photos")
        directory_lawyer = self.client.get(
            "/api/v1/lawyers/directory"
        ).json()["lawyers"][0]
        self.assertEqual(directory_lawyer["photo_attribution"], "Generated Photos")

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
        self.assertEqual(profile.json()["practice_level"], "licensed")

    def test_junior_profile_requires_supervisor_and_appears_in_directory(self):
        body = {
            "name": "Second Advocate",
            "specialization": "General",
            "experience": 1,
            "location": "Mysuru",
            "languages": "English",
            "consultation_fee": "250.00",
            "practice_level": "intern",
        }
        missing_supervisor = self.client.put(
            "/api/v1/lawyer/profile",
            headers=self.second_lawyer_headers,
            json=body,
        )
        self.assertEqual(missing_supervisor.status_code, 422)

        saved = self.client.put(
            "/api/v1/lawyer/profile",
            headers=self.second_lawyer_headers,
            json={**body, "supervisor_name": "Asha Advocate"},
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        profile = self.client.get(
            "/api/v1/lawyer/profile", headers=self.second_lawyer_headers
        ).json()
        self.assertEqual(profile["practice_level"], "intern")
        self.assertEqual(profile["supervisor_name"], "Asha Advocate")

        directory = self.client.get("/api/v1/lawyers/directory")
        self.assertEqual(directory.status_code, 200, directory.text)
        junior = next(
            item
            for item in directory.json()["lawyers"]
            if item["id"] == saved.json()["lawyer_id"]
        )
        self.assertTrue(junior["requires_supervision"])
        self.assertEqual(junior["practice_level"], "intern")

    def test_sample_dataset_is_shared_by_public_directory_and_recommendations(self):
        from app.scripts.import_sample_lawyers import import_sample_lawyers

        imported = import_sample_lawyers(self.session)
        self.assertEqual(imported, 100)
        self.session.execute(
            text(
                "UPDATE lawyers SET profile_photo_filename = "
                "'generated-test.webp' WHERE is_demo = 1"
            )
        )
        self.session.execute(text("""
            INSERT INTO users
                (id, full_name, email, password_hash, role, is_active, created_at)
            VALUES
                (1000, 'Public User', 'public-user@example.com', 'not-used',
                 'public_user', 1, CURRENT_TIMESTAMP)
        """))
        self.session.commit()

        directory = self.client.get("/api/v1/lawyers/directory")
        self.assertEqual(directory.status_code, 200, directory.text)
        sample_profiles = [
            profile
            for profile in directory.json()["lawyers"]
            if profile["is_sample_data"]
        ]
        self.assertEqual(len(sample_profiles), 100)
        self.assertTrue(
            all(
                profile["photo_attribution"] == "Generated Photos"
                for profile in sample_profiles
            )
        )
        self.assertEqual(
            {profile["lawyer_id"] for profile in sample_profiles},
            {f"L{index:03d}" for index in range(1, 101)},
        )
        self.assertNotIn(12, {profile["id"] for profile in directory.json()["lawyers"]})

        sample_photo = photo_storage.PHOTO_DIR / "generated-test.webp"
        sample_photo.parent.mkdir(parents=True, exist_ok=True)
        sample_photo.write_bytes(b"RIFF\x00\x00\x00\x00WEBP")
        sample_id = self.session.execute(
            text("SELECT id FROM lawyers WHERE source_lawyer_id = 'L001'")
        ).scalar_one()
        public_sample_photo = self.client.get(f"/api/v1/lawyers/{sample_id}/photo")
        self.assertEqual(public_sample_photo.status_code, 200)
        hidden_demo_photo = self.client.get("/api/v1/lawyers/12/photo")
        self.assertEqual(hidden_demo_photo.status_code, 404)

        recommendation = self.client.get(
            "/api/v1/lawyers/recommendations",
            params={
                "category": "Cyber Law",
                "question": (
                    "Please review a cyber-law document in Bengaluru and "
                    "answer in Kannada."
                ),
                "consultation_budget": 1000,
            },
            headers=self.customer_headers,
        )
        self.assertEqual(recommendation.status_code, 200, recommendation.text)
        lawyers = recommendation.json()["lawyers"]
        self.assertTrue(lawyers)
        self.assertTrue(all(lawyer["is_sample_data"] for lawyer in lawyers))
        self.assertTrue(
            all(lawyer["photo_attribution"] == "Generated Photos" for lawyer in lawyers)
        )
        self.assertIn(
            "cannot independently verify professional qualifications",
            recommendation.json()["eligibility_notice"],
        )

        property_result = self.client.get(
            "/api/v1/lawyers/recommendations",
            params={
                "category": "Family Law",
                "question": "Is the family property self-acquired or ancestral?",
            },
            headers=self.customer_headers,
        )
        self.assertEqual(property_result.status_code, 200, property_result.text)
        self.assertTrue(property_result.json()["lawyers"])
        self.assertEqual(
            property_result.json()["task"],
            "family_property_rights",
        )
        self.assertTrue(
            all(
                lawyer["specialization"] == "Family Law"
                for lawyer in property_result.json()["lawyers"]
            )
        )
        self.assertIn(
            "cannot independently verify professional qualifications",
            property_result.json()["eligibility_notice"],
        )
        self.assertIn(
            "cannot independently verify professional qualifications",
            recommendation.json()["eligibility_notice"],
        )

        for category in (
            "Property Law",
            "Criminal Law",
            "Cyber Law",
            "Family Law",
            "Employment Law",
        ):
            response = self.client.get(
                "/api/v1/lawyers/recommendations",
                params={"category": category},
                headers=self.customer_headers,
            )
            self.assertEqual(response.status_code, 200, response.text)
            if response.json()["lawyers"]:
                self.assertIn(
                    "cannot independently verify professional qualifications",
                    response.json()["eligibility_notice"],
                )
            else:
                self.assertIn("No active, non-demo", response.json()["eligibility_notice"])

        no_city_match = self.client.get(
            "/api/v1/lawyers/recommendations",
            params={"category": "Cyber Law", "location": "Reykjavik"},
            headers=self.customer_headers,
        )
        self.assertEqual(no_city_match.status_code, 200, no_city_match.text)
        self.assertTrue(no_city_match.json()["lawyers"])
        self.assertIn("other cities", no_city_match.json()["message"])

        no_budget_match = self.client.get(
            "/api/v1/lawyers/recommendations",
            params={"category": "Cyber Law", "consultation_budget": 1},
            headers=self.customer_headers,
        )
        self.assertEqual(no_budget_match.status_code, 200, no_budget_match.text)
        self.assertTrue(no_budget_match.json()["lawyers"])
        self.assertIn("fits within", no_budget_match.json()["message"])

        unauthenticated_profile = self.client.get("/api/v1/lawyer/profile")
        self.assertEqual(unauthenticated_profile.status_code, 401)
        self.assertEqual(
            self.client.get(
                "/api/v1/lawyer/profile",
                headers=self.second_lawyer_headers,
            ).json()["id"],
            None,
        )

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

    def test_admin_lawyer_profiles_include_demo_profiles_and_login_status(self):
        sample_account = AuthUser(
            email="sample-lawyer@example.com",
            full_name="Legacy Demo Profile",
            password_hash=hash_password("sample-password-long"),
            role="lawyer",
            is_active=True,
        )
        self.session.add(sample_account)
        self.session.flush()
        self.session.execute(
            text("UPDATE lawyers SET auth_user_id = :user_id WHERE id = 12"),
            {"user_id": sample_account.id},
        )
        self.session.commit()

        response = self.client.get(
            "/admin/lawyer-profiles",
            headers=self.admin_headers,
        )

        self.assertEqual(response.status_code, 200, response.text)
        profiles = response.json()["lawyers"]
        sample_profile = next(profile for profile in profiles if profile["id"] == 12)
        self.assertTrue(sample_profile["is_demo"])
        self.assertEqual(sample_profile["auth_email"], "sample-lawyer@example.com")
        self.assertTrue(sample_profile["auth_is_active"])
        self.assertIsNotNone(sample_profile["auth_created_at"])

    def test_historical_examples_are_exact_category_matches_and_not_assignments(self):
        dataset_path = Path(self.photo_dir.name) / "historical_cases.csv"
        with dataset_path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=[
                    "case_id",
                    "case_category",
                    "case_sub_category",
                    "case_stage",
                    "case_status",
                    "filing_date",
                    "jurisdiction",
                    "court_level",
                    "court_type",
                    "number_of_hearings",
                    "resolution_type",
                ],
            )
            writer.writeheader()
            for index in range(12):
                writer.writerow({
                    "case_id": f"CC{index:04}",
                    "case_category": "Family",
                    "case_sub_category": f"Family matter {index}",
                    "case_stage": "Hearing",
                    "case_status": "Pending",
                    "filing_date": "2024-01-01",
                    "jurisdiction": "Punjab",
                    "court_level": "District",
                    "court_type": "Family Court",
                    "number_of_hearings": "2",
                    "resolution_type": "",
                })
            writer.writerow({
                "case_id": "CC9999",
                "case_category": "Criminal",
                "case_sub_category": "Criminal matter",
                "case_stage": "Hearing",
                "case_status": "Pending",
            })

        dataset_patch = patch.object(
            profile_routes, "HISTORICAL_CASE_DATASET_PATH", dataset_path
        )
        dataset_patch.start()
        self.addCleanup(dataset_patch.stop)

        response = self.client.get(
            "/api/v1/lawyer/historical-case-examples",
            headers=self.lawyer_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["count"], 12)
        self.assertEqual(len(body["cases"]), 10)
        self.assertEqual(body["matched_category"], "Family")
        self.assertTrue(all(case["case_type"] == "Family" for case in body["cases"]))
        self.assertIn("not verified cases handled", body["notice"])

        self.session.execute(
            text("UPDATE lawyers SET specialization = 'Immigration Law' WHERE id = 10")
        )
        self.session.commit()
        unsupported = self.client.get(
            "/api/v1/lawyer/historical-case-examples",
            headers=self.lawyer_headers,
        )
        self.assertEqual(unsupported.status_code, 200, unsupported.text)
        self.assertEqual(unsupported.json()["count"], 13)
        self.assertEqual(len(unsupported.json()["cases"]), 10)
        self.assertIsNone(unsupported.json()["matched_category"])
        self.assertEqual(unsupported.json()["match_type"], "general_context")
        self.assertIn("General historical records are shown for context", unsupported.json()["notice"])

    def test_lawyer_analytics_and_ranking_endpoints_are_authenticated(self):
        unauthenticated = self.client.get("/api/v1/lawyer/analytics/overview")
        self.assertEqual(unauthenticated.status_code, 401)

        overview = self.client.get(
            "/api/v1/lawyer/analytics/overview",
            headers=self.lawyer_headers,
        )
        self.assertEqual(overview.status_code, 200, overview.text)
        self.assertGreater(overview.json()["total_cases"], 0)
        self.assertEqual(
            overview.json()["source"]["case_count"],
            overview.json()["total_cases"],
        )
        self.assertTrue(overview.json()["source"]["available"])
        self.assertEqual(
            overview.json()["source"]["scope"],
            "specialization_matched_my_cases_historical_examples",
        )

        ranked = self.client.get(
            "/api/v1/lawyer/ranking",
            params={"specialization": "Family Law", "location": "Bengaluru"},
            headers=self.lawyer_headers,
        )
        self.assertEqual(ranked.status_code, 200, ranked.text)
        self.assertEqual(ranked.json()["lawyers"][0]["lawyer_id"], 10)
        self.assertEqual(ranked.json()["lawyers"][0]["rank"], 1)
        self.assertGreater(ranked.json()["lawyers"][0]["score"], 35)
        self.assertEqual(ranked.json()["weights"]["experience"], 20)
        self.assertEqual(ranked.json()["weights"]["completed_consultations"], 30)
        self.assertEqual(ranked.json()["weights"]["client_ratings"], 50)

    def test_demo_lawyers_cannot_receive_consultation_requests(self):
        self.session.execute(text("""
            INSERT INTO users
                (id, full_name, email, password_hash, role, is_active, created_at)
            VALUES
                (1000, 'Public User', 'public@example.com', 'not-used',
                 'public_user', 1, CURRENT_TIMESTAMP)
        """))
        self.session.commit()

        response = self.client.post(
            "/api/v1/consultations",
            headers=self.customer_headers,
            json={
                "lawyer_id": 12,
                "subject": "Notary registration support",
                "description": "I need help with the application.",
                "contact_name": "Public User",
                "contact_email": "public@example.com",
                "contact_phone": "+1 555 010 4444",
                "requested_date": "2026-11-10T12:00:00",
            },
        )

        self.assertEqual(response.status_code, 409)
        self.assertIn("Demo lawyer profiles", response.json()["detail"])

    def test_consultation_requires_a_selected_lawyer(self):
        consultation_count = self.session.scalar(
            text("SELECT COUNT(*) FROM consultation_requests")
        )
        for lawyer_id in ("missing", None):
            request_data = {
                "subject": "Notary registration support",
                "description": "I need help with the application.",
                "contact_name": "Public User",
                "contact_email": "public@example.com",
                "contact_phone": "+1 555 010 4444",
                "requested_date": "2026-11-10T12:00:00",
            }
            if lawyer_id != "missing":
                request_data["lawyer_id"] = lawyer_id

            response = self.client.post(
                "/api/v1/consultations",
                headers=self.customer_headers,
                json=request_data,
            )

            self.assertEqual(response.status_code, 422)

        self.assertEqual(
            self.session.scalar(
                text("SELECT COUNT(*) FROM consultation_requests")
            ),
            consultation_count,
        )

    def test_completed_consultation_feedback_is_private_single_use_and_affects_performance_rank(self):
        self.session.execute(text("""
            INSERT INTO users
                (id, full_name, email, password_hash, role, is_active, created_at)
            VALUES
                (1000, 'Public User', 'public@example.com', 'not-used',
                 'public_user', 1, CURRENT_TIMESTAMP),
                (1001, 'Other User', 'other@example.com', 'not-used',
                 'public_user', 1, CURRENT_TIMESTAMP)
        """))
        for consultation_id, lawyer_id, status in (
            (100, 10, "Completed"),
            (101, 10, "Completed"),
            (102, 11, "Accepted"),
        ):
            self.session.execute(
                text("""
                    INSERT INTO consultation_requests
                        (id, user_id, lawyer_id, subject, description, contact_name,
                         contact_email, contact_phone, requested_date, status, created_at)
                    VALUES
                        (:id, 1000, :lawyer_id, 'Consultation', 'Details', 'Public User',
                         'public@example.com', '1234567890', '2025-01-01 10:00:00',
                         :status, CURRENT_TIMESTAMP)
                """),
                {"id": consultation_id, "lawyer_id": lawyer_id, "status": status},
            )
        self.session.commit()
        user_headers = {
            "Authorization": f"Bearer {create_token(1000, 'public_user', 'users')}"
        }
        other_user_headers = {
            "Authorization": f"Bearer {create_token(1001, 'public_user', 'users')}"
        }

        early_feedback = self.client.post(
            "/api/v1/consultations/102/feedback",
            headers=user_headers,
            json={"rating": 5, "comment": "Not completed yet"},
        )
        self.assertEqual(early_feedback.status_code, 409)
        other_user_feedback = self.client.post(
            "/api/v1/consultations/100/feedback",
            headers=other_user_headers,
            json={"rating": 5},
        )
        self.assertEqual(other_user_feedback.status_code, 404)

        feedback = self.client.post(
            "/api/v1/consultations/100/feedback",
            headers=user_headers,
            json={"rating": 5, "comment": "Helpful consultation"},
        )
        self.assertEqual(feedback.status_code, 201, feedback.text)
        self.assertEqual(feedback.json()["rating"], 5)
        duplicate = self.client.post(
            "/api/v1/consultations/100/feedback",
            headers=user_headers,
            json={"rating": 1},
        )
        self.assertEqual(duplicate.status_code, 409)

        consultations = self.client.get(
            "/api/v1/consultations/my",
            headers=user_headers,
        )
        self.assertEqual(consultations.status_code, 200, consultations.text)
        rated = next(
            item for item in consultations.json()["consultations"]
            if item["id"] == 100
        )
        self.assertTrue(rated["feedback_submitted"])
        self.assertEqual(rated["feedback_rating"], 5)
        unrated = next(
            item for item in consultations.json()["consultations"]
            if item["id"] == 101
        )
        self.assertFalse(unrated["feedback_submitted"])

        directory = self.client.get("/api/v1/lawyers/directory")
        self.assertEqual(directory.status_code, 200, directory.text)
        profiles = {item["id"]: item for item in directory.json()["lawyers"]}
        self.assertEqual(profiles[10]["completed_consultations"], 2)
        self.assertEqual(profiles[10]["average_rating"], 5.0)
        self.assertEqual(profiles[10]["rating_count"], 1)
        self.assertNotIn("comment", profiles[10])
        self.assertLess(profiles[10]["performance_rank"], profiles[11]["performance_rank"])
        self.assertGreater(profiles[10]["performance_score"], profiles[11]["performance_score"])

    def test_feedback_migration_unblocks_consultation_and_lawyer_directory_routes(self):
        self.session.execute(text("""
            INSERT INTO users
                (id, full_name, email, password_hash, role, is_active, created_at)
            VALUES
                (1000, 'Public User', 'public@example.com', 'unused',
                 'public_user', 1, CURRENT_TIMESTAMP)
        """))
        self.session.execute(text("""
            INSERT INTO consultation_requests
                (id, user_id, lawyer_id, subject, description, contact_name,
                 contact_email, contact_phone, requested_date, status, created_at)
            VALUES
                (100, 1000, 10, 'Family consultation', 'Question',
                 'Public User', 'public@example.com', '0000000000',
                 CURRENT_TIMESTAMP, 'Completed', CURRENT_TIMESTAMP)
        """))
        self.session.execute(text("DROP TABLE lawyer_feedback"))
        self.session.commit()

        self.assertTrue(migrate_lawyer_feedback(self.engine))

        directory = self.client.get("/api/v1/lawyers/directory")
        self.assertEqual(directory.status_code, 200, directory.text)

        consultations = self.client.get(
            "/api/v1/consultations/my",
            headers=self.customer_headers,
        )
        self.assertEqual(consultations.status_code, 200, consultations.text)
        self.assertEqual(consultations.json()["count"], 1)

        feedback = self.client.post(
            "/api/v1/consultations/100/feedback",
            headers=self.customer_headers,
            json={"rating": 5, "comment": "Helpful consultation"},
        )
        self.assertEqual(feedback.status_code, 201, feedback.text)

    def test_lawyer_csv_case_import_is_private_until_approval_then_joins_shared_analytics(self):
        csv_content = (
            "case_id,case_title,case_category,court,filing_date,status,decision_date\n"
            "CASE-OWN-100,Property dispute,Property Law,City Civil Court,"
            "2024-01-10,closed,2024-08-21\n"
        ).encode("utf-8")
        preview = self.client.post(
            "/api/v1/lawyer/cases/ingestion/preview",
            headers=self.lawyer_headers,
            files={"file": ("my-cases.csv", csv_content, "text/csv")},
        )
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(preview.json()["report"]["validation_status"], "valid")
        self.assertEqual(preview.json()["field_mappings"]["case_number"], "case_id")

        imported = self.client.post(
            "/api/v1/lawyer/cases/ingestion/import",
            headers=self.lawyer_headers,
            files={"file": ("my-cases.csv", csv_content, "text/csv")},
        )
        self.assertEqual(imported.status_code, 200, imported.text)
        self.assertEqual(imported.json()["case_count"], 1)
        self.assertEqual(imported.json()["approval_status"], "pending")

        own_cases = self.client.get(
            "/api/v1/lawyer/cases",
            headers=self.lawyer_headers,
        )
        self.assertEqual(own_cases.status_code, 200, own_cases.text)
        self.assertEqual(len(own_cases.json()["cases"]), 1)
        self.assertEqual(own_cases.json()["cases"][0]["case_number"], "CASE-OWN-100")
        self.assertTrue(own_cases.json()["cases"][0]["self_reported"])
        self.assertEqual(own_cases.json()["cases"][0]["approval_status"], "pending")

        other_lawyer_cases = self.client.get(
            "/api/v1/lawyer/cases",
            headers=self.second_lawyer_headers,
        )
        self.assertEqual(other_lawyer_cases.status_code, 200, other_lawyer_cases.text)
        self.assertEqual(other_lawyer_cases.json()["cases"], [])

        overview = self.client.get(
            "/api/v1/lawyer/analytics/overview",
            headers=self.lawyer_headers,
        )
        self.assertEqual(overview.status_code, 200, overview.text)
        self.assertEqual(overview.json()["source"]["uploaded_case_count"], 1)
        self.assertEqual(overview.json()["source"]["pending_upload_count"], 1)
        self.assertEqual(
            overview.json()["source"]["case_count"],
            overview.json()["total_cases"],
        )
        trends = self.client.get(
            "/api/v1/lawyer/analytics/case-trends",
            headers=self.lawyer_headers,
        )
        self.assertEqual(trends.status_code, 200, trends.text)
        january_filing = next(
            item for item in trends.json()["trends"] if item["month"] == "2024-01"
        )
        self.assertGreaterEqual(january_filing["filed"], 1)

        categories = self.client.get(
            "/api/v1/lawyer/analytics/case-categories",
            headers=self.lawyer_headers,
        )
        self.assertEqual(categories.status_code, 200, categories.text)
        self.assertTrue(
            any(item["label"] == "Property Law" for item in categories.json()["categories"])
        )

        approved = self.client.patch(
            f"/admin/datasets/{imported.json()['dataset_id']}/review",
            headers=self.admin_headers,
            data={"status": "approved", "review_notes": "Verified source"},
        )
        self.assertEqual(approved.status_code, 200, approved.text)

        shared_analytics = self.client.get(
            "/admin/analytics/cases",
            headers=self.admin_headers,
        )
        self.assertEqual(shared_analytics.status_code, 200, shared_analytics.text)
        lawyer_caseload = next(
            item
            for item in shared_analytics.json()["lawyer_caseloads"]["lawyers"]
            if item["lawyer_id"] == 10
        )
        self.assertEqual(lawyer_caseload["court_linked_cases"], 1)
        self.assertEqual(lawyer_caseload["cases"][0]["case_number"], "CASE-OWN-100")

    def test_lawyer_xlsx_case_import_and_manual_case_entry(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append([
            "case_number",
            "title",
            "case_type",
            "court_name",
            "filing_date",
            "status",
            "decision_date",
        ])
        sheet.append([
            "CASE-XLSX-100",
            "Employment dispute",
            "Employment Law",
            "Labour Court",
            "2025-02-01",
            "ongoing",
            None,
        ])
        workbook_bytes = tempfile.SpooledTemporaryFile()
        workbook.save(workbook_bytes)
        workbook_bytes.seek(0)
        xlsx_content = workbook_bytes.read()
        workbook_bytes.close()

        imported = self.client.post(
            "/api/v1/lawyer/cases/ingestion/import",
            headers=self.lawyer_headers,
            files={
                "file": (
                    "my-cases.xlsx",
                    xlsx_content,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        self.assertEqual(imported.status_code, 200, imported.text)
        self.assertEqual(imported.json()["case_count"], 1)

        manual = self.client.post(
            "/api/v1/lawyer/cases/manual",
            headers=self.lawyer_headers,
            json={
                "case_number": "CASE-MANUAL-100",
                "title": "Consumer complaint",
                "case_type": "Consumer Law",
                "court_name": "District Consumer Forum",
                "filing_date": "2025-03-01",
                "status": "pending",
                "decision_date": None,
            },
        )
        self.assertEqual(manual.status_code, 200, manual.text)
        self.assertEqual(manual.json()["case_count"], 1)
        self.assertEqual(manual.json()["approval_status"], "pending")

        uploaded_cases = self.client.get(
            "/api/v1/lawyer/cases",
            headers=self.lawyer_headers,
        )
        self.assertEqual(uploaded_cases.status_code, 200, uploaded_cases.text)
        self.assertEqual(
            {
                item["case_number"]
                for item in uploaded_cases.json()["cases"]
            },
            {"CASE-XLSX-100", "CASE-MANUAL-100"},
        )

    def test_lawyer_can_update_private_case_workflow_stage_without_approving_dataset(self):
        created = self.client.post(
            "/api/v1/lawyer/cases/manual",
            headers=self.lawyer_headers,
            json={
                "case_number": "CASE-STAGE-100",
                "title": "Stage workflow matter",
                "case_type": "Civil Law",
                "court_name": "City Civil Court",
                "filing_date": "2025-01-01",
                "status": "pending",
            },
        )
        self.assertEqual(created.status_code, 200, created.text)
        case_item = self.client.get(
            "/api/v1/lawyer/cases",
            headers=self.lawyer_headers,
        ).json()["cases"][0]
        self.assertEqual(case_item["workflow_stage"], "pending")

        updated = self.client.patch(
            f"/api/v1/lawyer/cases/{case_item['case_id']}/stage",
            headers=self.lawyer_headers,
            json={"workflow_stage": "in_review"},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["workflow_stage"], "in_review")

        accepted = self.client.patch(
            f"/api/v1/lawyer/cases/{case_item['case_id']}/stage",
            headers=self.lawyer_headers,
            json={"workflow_stage": "accepted"},
        )
        self.assertEqual(accepted.status_code, 200, accepted.text)
        refreshed = self.client.get(
            "/api/v1/lawyer/cases",
            headers=self.lawyer_headers,
        ).json()["cases"][0]
        self.assertEqual(refreshed["workflow_stage"], "accepted")
        self.assertEqual(refreshed["approval_status"], "pending")

        forbidden = self.client.patch(
            f"/api/v1/lawyer/cases/{case_item['case_id']}/stage",
            headers=self.second_lawyer_headers,
            json={"workflow_stage": "closed"},
        )
        self.assertEqual(forbidden.status_code, 404)
        invalid = self.client.patch(
            f"/api/v1/lawyer/cases/{case_item['case_id']}/stage",
            headers=self.lawyer_headers,
            json={"workflow_stage": "approved"},
        )
        self.assertEqual(invalid.status_code, 422)

    def test_lawyer_can_delete_only_their_own_case_dataset_and_rows(self):
        created = self.client.post(
            "/api/v1/lawyer/cases/manual",
            headers=self.lawyer_headers,
            json={
                "case_number": "CASE-DELETE-100",
                "title": "Dataset deletion matter",
                "case_type": "Civil Law",
                "court_name": "City Civil Court",
                "filing_date": "2025-01-01",
                "status": "pending",
            },
        )
        self.assertEqual(created.status_code, 200, created.text)
        dataset_id = created.json()["dataset_id"]
        self.session.expire_all()
        dataset = self.session.get(DatasetUpload, dataset_id)
        stored_path = case_import.UPLOAD_DIR / dataset.stored_filename
        canonical_filename = json.loads(dataset.validation_report)["canonical_filename"]
        canonical_path = case_import.UPLOAD_DIR / canonical_filename
        self.assertTrue(stored_path.exists())
        self.assertTrue(canonical_path.exists())

        other_lawyer_delete = self.client.delete(
            f"/api/v1/lawyer/cases/datasets/{dataset_id}",
            headers=self.second_lawyer_headers,
        )
        self.assertEqual(other_lawyer_delete.status_code, 404)

        deleted = self.client.delete(
            f"/api/v1/lawyer/cases/datasets/{dataset_id}",
            headers=self.lawyer_headers,
        )
        self.assertEqual(deleted.status_code, 204, deleted.text)
        self.session.expire_all()
        self.assertIsNone(self.session.get(DatasetUpload, dataset_id))
        self.assertEqual(
            self.session.query(UploadedCaseStatus)
            .filter(UploadedCaseStatus.dataset_id == dataset_id)
            .count(),
            0,
        )
        self.assertFalse(stored_path.exists())
        self.assertFalse(canonical_path.exists())
        remaining = self.client.get(
            "/api/v1/lawyer/cases",
            headers=self.lawyer_headers,
        )
        self.assertEqual(remaining.status_code, 200, remaining.text)
        self.assertEqual(remaining.json()["cases"], [])

    def test_lawyer_can_delete_one_case_without_it_returning_after_dataset_approval(self):
        csv_content = (
            "case_number,title,case_type,court_name,filing_date,status\n"
            "CASE-DELETE-ROW-1,First matter,Civil Law,City Civil Court,2025-01-01,pending\n"
            "CASE-DELETE-ROW-2,Second matter,Civil Law,City Civil Court,2025-01-02,ongoing\n"
        ).encode("utf-8")
        imported = self.client.post(
            "/api/v1/lawyer/cases/ingestion/import",
            headers=self.lawyer_headers,
            files={"file": ("delete-rows.csv", csv_content, "text/csv")},
        )
        self.assertEqual(imported.status_code, 200, imported.text)
        dataset_id = imported.json()["dataset_id"]
        imported_cases = self.client.get(
            "/api/v1/lawyer/cases",
            headers=self.lawyer_headers,
        ).json()["cases"]
        deleted_case = next(
            item for item in imported_cases if item["case_number"] == "CASE-DELETE-ROW-1"
        )

        forbidden = self.client.delete(
            f"/api/v1/lawyer/cases/{deleted_case['case_id']}",
            headers=self.second_lawyer_headers,
        )
        self.assertEqual(forbidden.status_code, 404)

        deleted = self.client.delete(
            f"/api/v1/lawyer/cases/{deleted_case['case_id']}",
            headers=self.lawyer_headers,
        )
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertFalse(deleted.json()["dataset_deleted"])
        self.session.expire_all()
        dataset = self.session.get(DatasetUpload, dataset_id)
        self.assertIn(
            "0",
            json.loads(dataset.validation_report)["excluded_case_keys"],
        )

        approved = self.client.patch(
            f"/admin/datasets/{dataset_id}/review",
            headers=self.admin_headers,
            data={"status": "approved", "review_notes": "Verified source"},
        )
        self.assertEqual(approved.status_code, 200, approved.text)

        self.session.expire_all()
        dataset_cases = (
            self.session.query(UploadedCaseStatus)
            .filter(UploadedCaseStatus.dataset_id == dataset_id)
            .all()
        )
        self.assertEqual(
            [case.case_number for case in dataset_cases],
            ["CASE-DELETE-ROW-2"],
        )
        remaining = self.client.get(
            "/api/v1/lawyer/cases",
            headers=self.lawyer_headers,
        )
        self.assertEqual(remaining.status_code, 200, remaining.text)
        self.assertEqual(
            [item["case_number"] for item in remaining.json()["cases"]],
            ["CASE-DELETE-ROW-2"],
        )

    def test_lawyer_manual_closed_case_requires_decision_date_and_duplicates_are_rejected(self):
        missing_decision = self.client.post(
            "/api/v1/lawyer/cases/manual",
            headers=self.lawyer_headers,
            json={
                "case_number": "CASE-CLOSED-100",
                "title": "Closed matter",
                "case_type": "Civil Law",
                "court_name": "City Civil Court",
                "filing_date": "2025-01-01",
                "status": "closed",
            },
        )
        self.assertEqual(missing_decision.status_code, 422)

        case_data = {
            "case_number": "CASE-DUPLICATE-100",
            "title": "Property matter",
            "case_type": "Property Law",
            "court_name": "City Civil Court",
            "filing_date": "2025-01-01",
            "status": "pending",
        }
        created = self.client.post(
            "/api/v1/lawyer/cases/manual",
            headers=self.lawyer_headers,
            json=case_data,
        )
        self.assertEqual(created.status_code, 200, created.text)
        duplicate = self.client.post(
            "/api/v1/lawyer/cases/manual",
            headers=self.lawyer_headers,
            json=case_data,
        )
        self.assertEqual(duplicate.status_code, 409)
        self.assertIn("already in your case list", duplicate.json()["detail"]["message"])

    def test_lawyer_predictions_use_historical_examples_not_linked_assignments(self):
        self._add_assigned_case_history(
            self.lawyer_account.id,
            "first-lawyer-history",
        )
        self._add_assigned_case_history(
            self.second_lawyer_account.id,
            "second-lawyer-history",
        )

        report = self.client.get(
            "/api/v1/lawyer/ml/my-case-history",
            headers=self.lawyer_headers,
        )
        self.assertEqual(report.status_code, 200, report.text)
        self.assertGreater(report.json()["source"]["case_count"], 10)
        self.assertEqual(
            report.json()["training_scope"],
            "specialization_matched_my_cases_historical_examples",
        )
        self.assertTrue(report.json()["duration_model"]["supported"])
        self.assertGreaterEqual(report.json()["duration_model"]["case_count"], 10)
        self.assertIn(
            report.json()["duration_model"]["selected_model"],
            {
                "RandomForestRegressor",
                "GradientBoostingRegressor",
                "DummyRegressor",
            },
        )
        self.assertIn(
            "selection_cv_mae_days",
            report.json()["duration_model"],
        )
        self.assertTrue(report.json()["category_model"]["supported"])
        self.assertEqual(report.json()["category_model"]["target"], "case_sub_category")
        self.assertIn(
            report.json()["category_model"]["selected_model"],
            {
                "RandomForestClassifier",
                "LogisticRegression",
                "DummyClassifier",
            },
        )
        self.assertIn(
            "selection_cv_accuracy",
            report.json()["category_model"],
        )

        response = self.client.post(
            "/api/v1/lawyer/predict/case-duration",
            headers=self.lawyer_headers,
            json={
                "filing_date": "2026-11-10",
                "case_type": "Family",
                "court_type": "District Court",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertGreater(response.json()["estimated_duration_days"], 0)
        self.assertIn(
            response.json()["evaluation"]["selected_model"],
            {
                "RandomForestRegressor",
                "GradientBoostingRegressor",
                "DummyRegressor",
            },
        )

        leakage_input = self.client.post(
            "/api/v1/lawyer/predict/case-duration",
            headers=self.lawyer_headers,
            json={
                "filing_date": "2026-11-10",
                "decision_date": "2027-01-01",
            },
        )
        self.assertEqual(leakage_input.status_code, 422)

        response = self.client.post(
            "/api/v1/lawyer/predict/case-category",
            headers=self.lawyer_headers,
            json={
                "filing_date": "2026-11-10",
                "court_type": "District Court",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["predicted_subcategory"])
        self.assertIn(
            response.json()["selected_model"],
            {
                "RandomForestClassifier",
                "LogisticRegression",
                "DummyClassifier",
            },
        )

        invalid_date = self.client.post(
            "/api/v1/lawyer/predict/case-category",
            headers=self.lawyer_headers,
            json={"filing_date": "not-a-date"},
        )
        self.assertEqual(invalid_date.status_code, 422)

        empty_category = self.client.post(
            "/api/v1/lawyer/predict/case-category",
            headers=self.lawyer_headers,
            json={},
        )
        self.assertEqual(empty_category.status_code, 422)

    def test_model_report_uses_same_examples_as_my_cases_without_assignment_schema(self):
        self.session.execute(text("DROP TABLE uploaded_case_statuses"))
        self.session.commit()
        response = self.client.get(
            "/api/v1/lawyer/analytics/model-metrics",
            headers=self.lawyer_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertGreater(response.json()["source"]["case_count"], 10)
        self.assertEqual(
            response.json()["source"]["source"],
            "my_cases_historical_examples",
        )
        self.assertTrue(response.json()["duration_model"]["supported"])
        self.assertTrue(response.json()["category_model"]["supported"])
        prediction = self.client.post(
            "/api/v1/lawyer/predict/case-duration",
            headers=self.lawyer_headers,
            json={"filing_date": "2026-11-10"},
        )
        self.assertEqual(prediction.status_code, 200, prediction.text)
        self.assertGreater(prediction.json()["estimated_duration_days"], 0)

    def test_dashboard_analytics_use_each_lawyers_historical_examples(self):
        self.session.execute(text("""
            INSERT INTO lawyers
                (id, name, specialization, experience, location, languages,
                 is_active, is_demo, auth_user_id)
            VALUES
                (13, 'Second Advocate', 'Criminal Law', 5, 'Mysuru', 'English', 1, 0, :user_id)
        """), {"user_id": self.second_lawyer_account.id})
        self.session.commit()

        dataset_path = Path(self.photo_dir.name) / "historical_examples.csv"
        with dataset_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=[
                    "case_id",
                    "case_category",
                    "case_sub_category",
                    "case_stage",
                    "case_status",
                    "filing_date",
                    "disposal_date",
                    "last_hearing_date",
                    "number_of_hearings",
                    "jurisdiction",
                    "court_level",
                    "court_type",
                    "resolution_type",
                ],
            )
            writer.writeheader()
            writer.writerows([
                {
                    "case_id": "F1",
                    "case_category": "Family",
                    "case_sub_category": "Family sample 1",
                    "case_status": "Disposed",
                    "filing_date": "2025-01-01",
                    "disposal_date": "2025-02-01",
                    "last_hearing_date": "2025-01-15",
                    "number_of_hearings": 3,
                    "court_type": "Family Court",
                    "court_level": "District",
                    "resolution_type": "Settled",
                },
                {
                    "case_id": "F2",
                    "case_category": "Family",
                    "case_sub_category": "Family sample 2",
                    "case_status": "Pending",
                    "filing_date": "2025-02-01",
                    "last_hearing_date": "2025-02-10",
                    "number_of_hearings": 2,
                    "court_type": "Civil Court",
                    "court_level": "High Court",
                    "resolution_type": "Not Yet Resolved",
                },
                {
                    "case_id": "C1",
                    "case_category": "Criminal",
                    "case_sub_category": "Criminal sample",
                    "case_status": "Disposed",
                    "filing_date": "2025-03-01",
                    "disposal_date": "2025-04-01",
                    "last_hearing_date": "2025-03-15",
                    "number_of_hearings": 4,
                    "court_type": "Criminal Court",
                    "court_level": "District",
                    "resolution_type": "Acquitted",
                },
            ])
        dataset_patch = patch.object(
            profile_routes,
            "HISTORICAL_CASE_DATASET_PATH",
            dataset_path,
        )
        dataset_patch.start()
        self.addCleanup(dataset_patch.stop)

        first_overview = self.client.get(
            "/api/v1/lawyer/analytics/overview",
            headers=self.lawyer_headers,
        )
        self.assertEqual(first_overview.status_code, 200, first_overview.text)
        first_data = first_overview.json()
        self.assertEqual(first_data["total_cases"], 2)
        self.assertEqual(first_data["source"]["case_count"], 2)
        self.assertEqual(
            first_data["source"]["scope"],
            "specialization_matched_my_cases_historical_examples",
        )
        self.assertEqual(first_data["source"]["matched_category"], "Family")
        self.assertEqual(first_data["completed_cases"], 1)
        self.assertEqual(first_data["pending_cases"], 1)
        self.assertEqual(first_data["average_duration_days"], 31)
        self.assertEqual(first_data["duration_case_count"], 1)
        self.assertEqual(sum(row["count"] for row in first_data["court_distribution"]), 2)

        second_overview = self.client.get(
            "/api/v1/lawyer/analytics/overview",
            headers=self.second_lawyer_headers,
        )
        self.assertEqual(second_overview.status_code, 200, second_overview.text)
        self.assertEqual(second_overview.json()["total_cases"], 1)
        self.assertEqual(
            second_overview.json()["source"]["matched_category"],
            "Criminal",
        )

        first_categories = self.client.get(
            "/api/v1/lawyer/analytics/case-categories",
            headers=self.lawyer_headers,
        )
        self.assertEqual(first_categories.status_code, 200, first_categories.text)
        self.assertEqual(first_categories.json()["total_cases"], 2)
        self.assertEqual(sum(item["count"] for item in first_categories.json()["categories"]), 2)

        first_trends = self.client.get(
            "/api/v1/lawyer/analytics/case-trends",
            headers=self.lawyer_headers,
        )
        self.assertEqual(first_trends.status_code, 200, first_trends.text)
        self.assertEqual(sum(item["filed"] for item in first_trends.json()["trends"]), 2)

        hearings = self.client.get(
            "/api/v1/lawyer/analytics/hearing-trends",
            headers=self.lawyer_headers,
        )
        self.assertEqual(hearings.status_code, 200, hearings.text)
        self.assertTrue(hearings.json()["available"])
        self.assertEqual(hearings.json()["total_reported_hearings"], 5)

    def test_ml_report_uses_historical_examples_without_assignment_schema(self):
        self.session.execute(text("DROP TABLE uploaded_case_statuses"))
        self.session.commit()
        response = self.client.get(
            "/api/v1/lawyer/ml/my-case-history",
            headers=self.lawyer_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["source"]["available"])
        self.assertGreater(response.json()["source"]["case_count"], 10)
        self.assertEqual(
            response.json()["source"]["source"],
            "my_cases_historical_examples",
        )

    def test_analytics_and_model_report_handle_unmapped_specialization(self):
        self.session.execute(
            text("UPDATE lawyers SET specialization = :specialization WHERE id = 10"),
            {"specialization": "Unmapped Legal Specialty"},
        )
        self.session.commit()

        for path in (
            "/api/v1/lawyer/analytics/overview",
            "/api/v1/lawyer/analytics/case-trends",
            "/api/v1/lawyer/analytics/case-categories",
            "/api/v1/lawyer/analytics/hearing-trends",
            "/api/v1/lawyer/ml/my-case-history",
        ):
            response = self.client.get(path, headers=self.lawyer_headers)
            self.assertEqual(response.status_code, 200, response.text)

        report = self.client.get(
            "/api/v1/lawyer/ml/my-case-history",
            headers=self.lawyer_headers,
        ).json()
        self.assertTrue(report["source"]["available"])
        self.assertEqual(report["source"]["match_type"], "general_context")
        self.assertGreater(report["source"]["case_count"], 0)
        self.assertNotIn("reason", report["source"])

    def test_composite_intellectual_property_specialization_has_analytics_data(self):
        self.session.execute(
            text("UPDATE lawyers SET specialization = :specialization WHERE id = 10"),
            {
                "specialization": (
                    "intellectual property rights, international trade law, "
                    "civil disputes"
                )
            },
        )
        self.session.commit()

        overview = self.client.get(
            "/api/v1/lawyer/analytics/overview",
            headers=self.lawyer_headers,
        )
        self.assertEqual(overview.status_code, 200, overview.text)
        self.assertGreater(overview.json()["total_cases"], 0)
        self.assertEqual(
            overview.json()["source"]["matched_category"],
            "Intellectual Property",
        )

        model_report = self.client.get(
            "/api/v1/lawyer/ml/my-case-history",
            headers=self.lawyer_headers,
        )
        self.assertEqual(model_report.status_code, 200, model_report.text)
        self.assertTrue(model_report.json()["source"]["available"])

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
                json={
                    "email": email,
                    "password": "valid-password-123",
                    "role": role,
                },
            )
            self.assertEqual(login.status_code, 200)
            self.assertEqual(login.json()["user"]["role"], role)
            self.assertTrue(login.json()["access_token"])

            other_role = "lawyer" if role == "public_user" else "public_user"
            mismatched_login = self.client.post(
                "/api/v1/auth/login",
                json={
                    "email": email,
                    "password": "valid-password-123",
                    "role": other_role,
                },
            )
            self.assertEqual(mismatched_login.status_code, 401)
            self.assertEqual(
                mismatched_login.json()["detail"],
                "Invalid email or password for the selected account type.",
            )

        missing_role = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "new-customer@example.com",
                "password": "valid-password-123",
            },
        )
        self.assertEqual(missing_role.status_code, 422)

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