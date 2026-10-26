import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.update(
    {
        "DB_HOST": "localhost",
        "DB_PORT": "3306",
        "DB_NAME": "legal_assistance_test",
        "DB_USER": "test",
        "DB_PASSWORD": "test",
        "DB_SSL_REQUIRED": "false",
        "AUTH_TOKEN_SECRET": "legal-workflow-test-secret-longer-than-32-bytes",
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
from app.models.legal_workflow import LawyerProfile, UserProfile
from pwdlib import PasswordHash
from app.user import legalchat_route


class LegalWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False)
        self.session = self.Session()

        self.user = AuthUser(
            email="user@example.test",
            password_hash=hash_password("user-password-long"),
            role="public_user",
            is_active=True,
        )
        self.other_user = AuthUser(
            email="other@example.test",
            password_hash=hash_password("other-password-long"),
            role="public_user",
            is_active=True,
        )
        self.lawyer_account = AuthUser(
            email="lawyer@example.test",
            password_hash=hash_password("lawyer-password-long"),
            role="lawyer",
            is_active=True,
        )
        self.other_lawyer_account = AuthUser(
            email="other-lawyer@example.test",
            password_hash=hash_password("other-lawyer-password-long"),
            role="lawyer",
            is_active=True,
        )
        self.session.add_all(
            [self.user, self.other_user, self.lawyer_account, self.other_lawyer_account]
        )
        self.session.flush()
        self.session.add_all(
            [
                UserProfile(user_id=self.user.id, full_name="Test User"),
                UserProfile(user_id=self.other_user.id, full_name="Other User"),
                LawyerProfile(
                    user_id=self.lawyer_account.id,
                    full_name="Test Lawyer",
                    specialization="Property Law",
                    experience_years=8,
                    city="Bengaluru",
                    languages="English, Kannada",
                    is_active=True,
                    is_verified=True,
                ),
                LawyerProfile(
                    user_id=self.other_lawyer_account.id,
                    full_name="Other Lawyer",
                    specialization="Property Law",
                    experience_years=3,
                    city="Mysuru",
                    languages="English",
                    is_active=True,
                    is_verified=True,
                ),
            ]
        )
        self.session.commit()

        self.lawyer_profile = (
            self.session.query(LawyerProfile)
            .filter_by(user_id=self.lawyer_account.id)
            .one()
        )

        def override_get_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)
        self.user_headers = self._headers(self.user)
        self.other_user_headers = self._headers(self.other_user)
        self.lawyer_headers = self._headers(self.lawyer_account)
        self.other_lawyer_headers = self._headers(self.other_lawyer_account)

    def tearDown(self):
        self.session.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    @staticmethod
    def _headers(account):
        return {"Authorization": f"Bearer {create_access_token(account)}"}

    def _query(self, headers=None):
        response = self.client.post(
            "/api/v1/legal-queries",
            json={"question": "My landlord withheld the rental deposit.", "category": "Property Law"},
            headers=headers or self.user_headers,
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def _request(self, query_id, headers=None):
        response = self.client.post(
            "/api/v1/consultations",
            json={
                "lawyer_id": self.lawyer_profile.id,
                "legal_query_id": query_id,
                "subject": "Rental deposit consultation",
                "description": "Please advise on general next steps.",
            },
            headers=headers or self.user_headers,
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def _slot(self, lawyer_headers=None, days=3):
        starts_at = datetime.now(timezone.utc) + timedelta(days=days)
        starts_at = starts_at.replace(minute=0, second=0, microsecond=0)
        ends_at = starts_at + timedelta(hours=1)
        response = self.client.post(
            "/api/v1/lawyer/availability",
            json={
                "starts_at": starts_at.isoformat(),
                "ends_at": ends_at.isoformat(),
                "mode": "online",
            },
            headers=lawyer_headers or self.lawyer_headers,
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_user_and_lawyer_registration_share_auth_users(self):
        user_registration = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "New User",
                "email": "new-user@example.com",
                "password": "new-user-password",
            },
        )
        self.assertEqual(user_registration.status_code, 201, user_registration.text)
        user_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "new-user@example.com", "password": "new-user-password"},
        )
        self.assertEqual(user_login.status_code, 200, user_login.text)
        self.assertEqual(user_login.json()["user"]["role"], "public_user")

        lawyer_registration = self.client.post(
            "/api/v1/auth/register/lawyer",
            json={
                "full_name": "New Lawyer",
                "email": "new-lawyer@example.com",
                "password": "new-lawyer-password",
                "specialization": "Family Law",
                "experience_years": 4,
                "city": "Bengaluru",
                "languages": "English, Kannada",
            },
        )
        self.assertEqual(lawyer_registration.status_code, 201, lawyer_registration.text)
        lawyer_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "new-lawyer@example.com", "password": "new-lawyer-password"},
        )
        self.assertEqual(lawyer_login.status_code, 200, lawyer_login.text)
        self.assertEqual(lawyer_login.json()["user"]["role"], "lawyer")
        lawyer_profile = (
            self.session.query(LawyerProfile)
            .filter_by(user_id=lawyer_login.json()["user"]["id"])
            .one()
        )
        self.assertFalse(lawyer_profile.is_verified)

    def test_legacy_public_user_login_adopts_shared_identity_without_deleting_source(self):
        legacy_hash = PasswordHash.recommended().hash("legacy-user-password")
        self.session.execute(
            text(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY,
                    full_name VARCHAR(150) NOT NULL,
                    email VARCHAR(255) NOT NULL,
                    password_hash VARCHAR(255) NOT NULL,
                    role VARCHAR(30) NOT NULL,
                    is_active BOOLEAN NOT NULL,
                    created_at DATETIME NOT NULL
                )
                """
            )
        )
        self.session.execute(
            text(
                """
                INSERT INTO users
                    (id, full_name, email, password_hash, role, is_active, created_at)
                VALUES
                    (1, 'Legacy User', 'legacy@example.com', :password_hash,
                     'public_user', 1, :created_at)
                """
            ),
            {"password_hash": legacy_hash, "created_at": datetime.utcnow()},
        )
        self.session.commit()

        response = self.client.post(
            "/api/v1/auth/login",
            json={"email": "legacy@example.com", "password": "legacy-user-password"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        account_id = response.json()["user"]["id"]
        account = self.session.get(AuthUser, account_id)
        self.assertEqual(account.role, "public_user")
        self.assertEqual(self.session.get(UserProfile, account_id).full_name, "Legacy User")
        self.assertEqual(
            self.session.execute(text("SELECT COUNT(*) FROM users WHERE id = 1")).scalar_one(),
            1,
        )

    def _approve(self, request_id):
        response = self.client.patch(
            f"/api/v1/lawyer/requests/{request_id}/decision",
            json={"decision": "approved"},
            headers=self.lawyer_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)

    def test_query_recommendation_request_decision_and_private_chat(self):
        query = self._query()
        self.assertEqual(query["category"], "Property Law")

        recommendations = self.client.get(
            "/api/v1/lawyers/recommendations",
            params={"category": "Property Law"},
            headers=self.user_headers,
        )
        self.assertEqual(recommendations.status_code, 200, recommendations.text)
        self.assertEqual(recommendations.json()["lawyers"][0]["id"], self.lawyer_profile.id)

        request = self._request(query["id"])
        self.assertEqual(request["status"], "pending")
        assigned_requests = self.client.get(
            "/api/v1/lawyer/requests", headers=self.lawyer_headers
        )
        self.assertEqual(assigned_requests.status_code, 200)
        self.assertEqual(assigned_requests.json()["requests"][0]["id"], request["id"])

        unauthorized_decision = self.client.patch(
            f"/api/v1/lawyer/requests/{request['id']}/decision",
            json={"decision": "approved"},
            headers=self.other_lawyer_headers,
        )
        self.assertEqual(unauthorized_decision.status_code, 404)
        self._approve(request["id"])

        messages_before = self.client.get(
            f"/api/v1/consultations/{request['id']}/messages",
            headers=self.user_headers,
        )
        self.assertEqual(messages_before.status_code, 200)
        self.assertEqual(messages_before.json()["messages"], [])

        sent = self.client.post(
            f"/api/v1/consultations/{request['id']}/messages",
            json={"body": "I have the rental agreement."},
            headers=self.user_headers,
        )
        self.assertEqual(sent.status_code, 201, sent.text)
        received = self.client.get(
            f"/api/v1/lawyer/requests/{request['id']}/messages",
            headers=self.lawyer_headers,
        )
        self.assertEqual(received.status_code, 200)
        self.assertEqual(received.json()["messages"][0]["body"], "I have the rental agreement.")

        private_query = self.client.get(
            f"/api/v1/legal-queries/my/{query['id']}",
            headers=self.other_user_headers,
        )
        self.assertEqual(private_query.status_code, 404)
        private_chat = self.client.get(
            f"/api/v1/consultations/{request['id']}/messages",
            headers=self.other_user_headers,
        )
        self.assertEqual(private_chat.status_code, 404)

        user_requests = self.client.get(
            "/api/v1/consultations/my", headers=self.user_headers
        )
        self.assertEqual(user_requests.json()["requests"][0]["status"], "approved")

    def test_query_is_saved_with_transparent_guidance_when_model_is_unavailable(self):
        class UnavailableModelClient:
            def __init__(self, timeout):
                self.timeout = timeout

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            async def post(self, *_args, **_kwargs):
                raise RuntimeError("optional model service is unavailable")

        with patch.object(legalchat_route.httpx, "AsyncClient", UnavailableModelClient):
            response = self.client.post(
                "/api/v1/legal-chat",
                json={
                    "question": "My landlord withheld the rental deposit.",
                    "language": "English",
                    "category": "Property Law",
                },
                headers=self.user_headers,
            )

        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["analysis_status"], "baseline")
        self.assertEqual(data["source"], "transparent_baseline")
        self.assertIn("No law or citation was generated", data["answer"])
        saved = self.client.get("/api/v1/legal-queries/my", headers=self.user_headers)
        self.assertEqual(saved.json()["queries"][0]["id"], data["query_id"])
        self.assertEqual(saved.json()["queries"][0]["analysis_status"], "baseline")

    def test_rejected_request_cannot_book_or_open_chat(self):
        query = self._query()
        request = self._request(query["id"])
        rejected = self.client.patch(
            f"/api/v1/lawyer/requests/{request['id']}/decision",
            json={"decision": "rejected"},
            headers=self.lawyer_headers,
        )
        self.assertEqual(rejected.status_code, 200)
        slot = self._slot()

        booking = self.client.post(
            "/api/v1/appointments",
            json={"request_id": request["id"], "slot_id": slot["id"], "mode": "online"},
            headers=self.user_headers,
        )
        self.assertEqual(booking.status_code, 409)
        chat = self.client.get(
            f"/api/v1/consultations/{request['id']}/messages",
            headers=self.user_headers,
        )
        self.assertEqual(chat.status_code, 403)

    def test_approved_booking_conflicts_reschedule_and_status_persistence(self):
        first_query = self._query()
        second_query = self._query()
        first_request = self._request(first_query["id"])
        second_request = self._request(second_query["id"])
        self._approve(first_request["id"])
        self._approve(second_request["id"])

        first_slot = self._slot(days=4)
        proposed_slot = self._slot(days=5)
        first_booking = self.client.post(
            "/api/v1/appointments",
            json={"request_id": first_request["id"], "slot_id": first_slot["id"], "mode": "online"},
            headers=self.user_headers,
        )
        self.assertEqual(first_booking.status_code, 201, first_booking.text)
        self.assertEqual(first_booking.json()["status"], "pending_confirmation")
        booked_slot_removal = self.client.delete(
            f"/api/v1/lawyer/availability/{first_slot['id']}",
            headers=self.lawyer_headers,
        )
        self.assertEqual(booked_slot_removal.status_code, 409)

        proposal = self.client.patch(
            f"/api/v1/lawyer/appointments/{first_booking.json()['id']}/decision",
            json={"action": "propose", "proposed_slot_id": proposed_slot["id"]},
            headers=self.lawyer_headers,
        )
        self.assertEqual(proposal.status_code, 200, proposal.text)
        self.assertEqual(proposal.json()["status"], "reschedule_proposed")

        accepted = self.client.post(
            f"/api/v1/appointments/{first_booking.json()['id']}/accept-reschedule",
            headers=self.user_headers,
        )
        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertEqual(accepted.json()["status"], "confirmed")

        conflicting_booking = self.client.post(
            "/api/v1/appointments",
            json={"request_id": second_request["id"], "slot_id": proposed_slot["id"], "mode": "online"},
            headers=self.user_headers,
        )
        self.assertEqual(conflicting_booking.status_code, 409)

        user_appointments = self.client.get(
            "/api/v1/appointments/my", headers=self.user_headers
        )
        lawyer_appointments = self.client.get(
            "/api/v1/lawyer/appointments", headers=self.lawyer_headers
        )
        self.assertEqual(user_appointments.status_code, 200)
        self.assertEqual(lawyer_appointments.status_code, 200)
        self.assertEqual(user_appointments.json()["appointments"][0]["status"], "confirmed")
        self.assertEqual(lawyer_appointments.json()["appointments"][0]["status"], "confirmed")

    def test_overlapping_availability_and_invalid_repeated_decision_are_rejected(self):
        query = self._query()
        request = self._request(query["id"])
        self._approve(request["id"])
        first_slot = self._slot(days=6)
        starts_at = datetime.fromisoformat(first_slot["starts_at"].replace("Z", "+00:00"))
        overlapping = self.client.post(
            "/api/v1/lawyer/availability",
            json={
                "starts_at": (starts_at + timedelta(minutes=30)).isoformat(),
                "ends_at": (starts_at + timedelta(hours=2)).isoformat(),
                "mode": "online",
            },
            headers=self.lawyer_headers,
        )
        self.assertEqual(overlapping.status_code, 409)

        rejected = self.client.patch(
            f"/api/v1/lawyer/requests/{request['id']}/decision",
            json={"decision": "rejected"},
            headers=self.lawyer_headers,
        )
        self.assertEqual(rejected.status_code, 409)

        other_lawyer_removal = self.client.delete(
            f"/api/v1/lawyer/availability/{first_slot['id']}",
            headers=self.other_lawyer_headers,
        )
        self.assertEqual(other_lawyer_removal.status_code, 404)
        removed_slot = self.client.delete(
            f"/api/v1/lawyer/availability/{first_slot['id']}",
            headers=self.lawyer_headers,
        )
        self.assertEqual(removed_slot.status_code, 200)

    def test_rejected_appointment_can_be_rebooked_on_another_slot(self):
        query = self._query()
        request = self._request(query["id"])
        self._approve(request["id"])
        first_slot = self._slot(days=8)
        second_slot = self._slot(days=9)
        first_booking = self.client.post(
            "/api/v1/appointments",
            json={"request_id": request["id"], "slot_id": first_slot["id"], "mode": "online"},
            headers=self.user_headers,
        )
        self.assertEqual(first_booking.status_code, 201, first_booking.text)

        rejected = self.client.patch(
            f"/api/v1/lawyer/appointments/{first_booking.json()['id']}/decision",
            json={"action": "reject"},
            headers=self.lawyer_headers,
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["status"], "rejected")

        replacement = self.client.post(
            "/api/v1/appointments",
            json={"request_id": request["id"], "slot_id": second_slot["id"], "mode": "online"},
            headers=self.user_headers,
        )
        self.assertEqual(replacement.status_code, 201, replacement.text)
        self.assertEqual(replacement.json()["id"], first_booking.json()["id"])
        self.assertEqual(replacement.json()["status"], "pending_confirmation")


if __name__ == "__main__":
    unittest.main()