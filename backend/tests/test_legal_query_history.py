import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.update(
    {
        "JWT_SECRET": "public-legal-history-test-secret-at-least-32-bytes",
        "DB_HOST": "localhost",
        "DB_PORT": "3306",
        "DB_NAME": "legal_assistance_test",
        "DB_USER": "test",
        "DB_PASSWORD": "test",
        "DB_SSL_REQUIRED": "false",
    }
)

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.user import legal_query_routes


class FakeDatabase:
    def __init__(self, rows=None, active=True):
        self.rows = rows or []
        self.active = active
        self.statements = []

    def get(self, _model, _user_id):
        return (
            SimpleNamespace(is_active=True, role="public_user")
            if self.active
            else None
        )

    def execute(self, statement, parameters):
        query = str(statement)
        self.statements.append((query, parameters))
        if query.lstrip().startswith("SELECT id FROM users"):
            return SimpleNamespace(
                first=lambda: (parameters["user_id"],) if self.active else None
            )
        return SimpleNamespace(
            mappings=lambda: SimpleNamespace(all=lambda: self.rows)
        )


def create_client(database):
    app = FastAPI()
    app.include_router(legal_query_routes.router)
    app.dependency_overrides[legal_query_routes.get_db] = lambda: database
    return TestClient(app)


class LegalQueryHistoryTests(unittest.TestCase):
    def _get_history(self, database, claims):
        with (
            patch.object(legal_query_routes.jwt, "decode", return_value=claims),
            patch.object(legal_query_routes, "get_jwt_secret", return_value="secret"),
            create_client(database) as client,
        ):
            return client.get(
                "/api/v1/legal-queries/my",
                headers={"Authorization": "Bearer test-token"},
            )

    def test_auth_user_history_uses_its_own_foreign_key(self):
        database = FakeDatabase(
            rows=[{
                "id": 5,
                "question": "My landlord kept the rental deposit",
                "answer": "Answer",
                "category": "Property Law",
                "status": "submitted",
                "created_at": "2026-01-01T00:00:00",
            }]
        )
        response = self._get_history(
            database,
            {
                "sub": "42",
                "account_source": "auth_users",
                "role": "public_user",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["queries"][0]["answer"], "Answer")
        self.assertEqual(
            response.json()["queries"][0]["matched_keyword"],
            "landlord",
        )
        query, parameters = database.statements[0]
        self.assertIn("WHERE auth_user_id = :user_id", query)
        self.assertEqual(parameters, {"user_id": 42})

    def test_legacy_user_history_remains_scoped_to_users_table(self):
        database = FakeDatabase(rows=[])
        response = self._get_history(
            database,
            {"sub": "17", "role": "public_user"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(database.statements), 2)
        query, parameters = database.statements[1]
        self.assertIn("WHERE user_id = :user_id", query)
        self.assertEqual(parameters, {"user_id": 17})

    def test_inactive_auth_user_cannot_read_history(self):
        database = FakeDatabase(active=False)
        response = self._get_history(
            database,
            {
                "sub": "42",
                "account_source": "auth_users",
                "role": "public_user",
            },
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(database.statements, [])

    def test_non_public_role_cannot_read_legal_history(self):
        response = self._get_history(
            FakeDatabase(),
            {"sub": "42", "account_source": "auth_users", "role": "lawyer"},
        )

        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
