import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core import security
from app.core.security import (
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


if __name__ == "__main__":
    unittest.main()
