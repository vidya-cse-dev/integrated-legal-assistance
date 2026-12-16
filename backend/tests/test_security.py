import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core import security
from app.core.security import (
    TOKEN_LIFETIME_SECONDS,
    Principal,
    create_access_token,
    get_current_principal,
    hash_password,
    require_admin,
    require_approved_staff,
    verify_password,
)
from app.models.auth_user import AuthUser
from app.models.court_access_request import CourtAccessRequest
from app.user import auth_routes as user_auth_routes


class FakeQuery:
    def __init__(self, result):
        self.result = result

    def filter(self, *_conditions):
        return self

    def first(self):
        return self.result


class FakeAuthSession:
    def __init__(self, user):
        self.user = user

    def query(self, model):
        return FakeQuery(self.user if model is AuthUser else None)

    def get(self, model, _record_id):
        return self.user if model is AuthUser else None

    def commit(self):
        return None


class FakeRegistrationSession:
    def __init__(self):
        self.added_user = None

    def query(self, _model):
        return FakeQuery(None)

    def execute(self, *_args, **_kwargs):
        return SimpleNamespace(first=lambda: None)

    def add(self, user):
        self.added_user = user

    def commit(self):
        return None

    def refresh(self, user):
        user.id = 19


class FakeSession:
    def __init__(self, user, access_request=None):
        self.user = user
        self.access_request = access_request

    def get(self, model, _record_id):
        if model is AuthUser:
            return self.user
        if model is CourtAccessRequest:
            return self.access_request
        return None


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.secret_patch = patch.dict(
            os.environ,
            {"AUTH_TOKEN_SECRET": "a-test-secret-that-is-long-enough-123456"},
        )
        self.secret_patch.start()
        self.addCleanup(self.secret_patch.stop)

    def test_password_hash_is_salted_and_verifiable(self):
        first_hash = hash_password("long-test-password")
        second_hash = hash_password("long-test-password")
        self.assertNotEqual(first_hash, second_hash)
        self.assertTrue(verify_password("long-test-password", first_hash))
        self.assertFalse(verify_password("incorrect-password", first_hash))

    def test_signed_token_authenticates_active_administrator(self):
        user = AuthUser(id=8, email="admin@example.test", role="admin", is_active=True)
        token = create_access_token(user)
        principal = get_current_principal(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=token),
            FakeSession(user),
        )
        self.assertEqual(principal.user.id, 8)
        self.assertEqual(require_admin(principal).user.role, "admin")

    def test_staff_access_token_lifetime_supports_persistent_sessions(self):
        user = AuthUser(id=8, email="admin@example.test", role="admin", is_active=True)
        with patch.object(security.time, "time", return_value=2_000_000_000):
            claims = security._decode_token(create_access_token(user))

        self.assertEqual(claims["exp"] - claims["iat"], TOKEN_LIFETIME_SECONDS)

    def test_tampered_and_expired_tokens_are_rejected(self):
        user = AuthUser(id=8, email="admin@example.test", role="admin", is_active=True)
        token = create_access_token(user)
        with self.assertRaises(HTTPException):
            security._decode_token(token + "tampered")

        with patch.object(security.time, "time", return_value=2_000_000_000):
            with self.assertRaises(HTTPException):
                security._decode_token(token)

    def test_staff_access_requires_current_approval(self):
        user = AuthUser(
            id=9,
            email="staff@example.test",
            role="court_staff",
            is_active=True,
            access_request_id=4,
        )
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer", credentials=create_access_token(user)
        )
        approved_request = CourtAccessRequest(id=4, status="approved")
        principal = get_current_principal(
            credentials, FakeSession(user, approved_request)
        )
        self.assertEqual(require_approved_staff(principal).user.id, 9)

        rejected_request = CourtAccessRequest(id=4, status="rejected")
        with self.assertRaises(HTTPException) as raised:
            get_current_principal(credentials, FakeSession(user, rejected_request))
        self.assertEqual(raised.exception.status_code, 403)

    def test_role_guards_reject_the_wrong_role(self):
        staff = AuthUser(
            id=9,
            email="staff@example.test",
            role="court_staff",
            is_active=True,
            access_request_id=4,
        )
        principal = Principal(staff, CourtAccessRequest(id=4, status="approved"))
        with self.assertRaises(HTTPException):
            require_admin(principal)

        admin = AuthUser(id=8, email="admin@example.test", role="admin", is_active=True)
        with self.assertRaises(HTTPException):
            require_approved_staff(Principal(admin, None))

    def test_auth_user_public_account_can_log_in_and_load_profile(self):
        user = AuthUser(
            id=17,
            email="public@example.com",
            password_hash=hash_password("sample-public-password"),
            role="public_user",
            is_active=True,
        )
        db = FakeAuthSession(user)
        jwt_secret = "a-separate-jwt-secret-that-is-long-enough"

        with patch.object(user_auth_routes, "JWT_SECRET", jwt_secret):
            result = user_auth_routes.login(
                user_auth_routes.LoginRequest(
                    email="public@example.com",
                    password="sample-public-password",
                    role="public_user",
                ),
                db,
            )
            payload = jwt.decode(
                result["access_token"],
                jwt_secret,
                algorithms=[user_auth_routes.JWT_ALGORITHM],
            )
            profile = user_auth_routes.me(
                HTTPAuthorizationCredentials(
                    scheme="Bearer",
                    credentials=result["access_token"],
                ),
                db,
            )

        self.assertEqual(int(payload["sub"]), user.id)
        self.assertEqual(payload["role"], "public_user")
        self.assertEqual(payload["exp"] - payload["iat"], TOKEN_LIFETIME_SECONDS)
        self.assertEqual(profile["id"], user.id)
        self.assertEqual(profile["email"], user.email)

    def test_auth_user_admin_login_keeps_staff_token_format(self):
        user = AuthUser(
            id=18,
            email="admin@example.com",
            password_hash=hash_password("sample-admin-password"),
            role="admin",
            is_active=True,
        )
        db = FakeAuthSession(user)

        result = user_auth_routes.login(
            user_auth_routes.LoginRequest(
                email="admin@example.com",
                password="sample-admin-password",
                role="admin",
            ),
            db,
        )
        payload = security._decode_token(result["access_token"])

        self.assertEqual(result["user"]["role"], "admin")
        self.assertEqual(payload["sub"], user.id)
        self.assertEqual(payload["role"], "admin")

    def test_lawyer_signup_creates_hashed_auth_user(self):
        db = FakeRegistrationSession()
        response = user_auth_routes.register(
            user_auth_routes.RegisterRequest(
                full_name="Sample Lawyer",
                email="lawyer@example.com",
                password="sample-lawyer-password",
                role="lawyer",
            ),
            db,
        )

        self.assertEqual(db.added_user.role, "lawyer")
        self.assertTrue(
            verify_password("sample-lawyer-password", db.added_user.password_hash)
        )
        self.assertEqual(response["user"]["role"], "lawyer")
        self.assertEqual(response["user"]["full_name"], "Sample Lawyer")

    def test_auth_user_profile_update_persists_and_reads_profile_fields(self):
        user = AuthUser(
            id=24,
            email="profile@example.com",
            full_name="Profile User",
            role="public_user",
            is_active=True,
        )
        db = FakeAuthSession(user)
        profile = user_auth_routes.ProfileUpdate(
            full_name="Updated User",
            email="profile@example.com",
            phone="1234567890",
            address="4 Main Street",
            city="Bengaluru",
            state="Karnataka",
            preferred_language="Kannada",
        )

        with patch.object(user_auth_routes, "JWT_SECRET", "a-profile-test-secret-long-enough"):
            token = user_auth_routes.create_token(
                user.id,
                user.role,
                account_source="auth_users",
            )
            credentials = HTTPAuthorizationCredentials(
                scheme="Bearer",
                credentials=token,
            )
            saved = user_auth_routes.update_profile(profile, credentials, db)
            loaded = user_auth_routes.get_profile(credentials, db)

        self.assertEqual(user.full_name, "Updated User")
        self.assertEqual(saved["phone"], "1234567890")
        self.assertEqual(loaded["city"], "Bengaluru")
        self.assertEqual(loaded["preferred_language"], "Kannada")


if __name__ == "__main__":
    unittest.main()
