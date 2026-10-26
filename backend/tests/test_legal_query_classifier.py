import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.update(
    {
        "JWT_SECRET": "legal-query-classifier-test-secret-at-least-32-bytes",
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

from app.user import legal_query_classification_routes
from app.user.legal_workflow_routes import router as legal_workflow_router
from app.user.legal_query_classifier import (
    MODEL_PATH,
    SUPPORTED_CATEGORIES,
    classify_question,
    load_classifier,
)
from scripts.train_legal_query_classifier import load_dataset

app = FastAPI()
app.include_router(legal_query_classification_routes.router)
app.include_router(legal_workflow_router)
app.include_router(legal_query_classification_routes.router)


class LegalQueryClassifierTests(unittest.TestCase):
    def setUp(self):
        load_classifier.cache_clear()

    def tearDown(self):
        load_classifier.cache_clear()

    def test_classifier_predicts_each_supported_category(self):
        examples = {
            "Property Law": "My landlord refuses to return my rental deposit.",
            "Family Law": "My former partner is refusing to follow our child custody order.",
            "Criminal Law": "Someone assaulted me and I want to report it to police.",
            "Employment Law": "My employer has not paid my salary for two months.",
            "Consumer Rights": "The shop refuses to refund a broken product under warranty.",
            "Cyber Law": "Someone is using my bank details without permission.",
            "General": "Can you explain how a civil court case usually works?",
        }

        for expected_category, question in examples.items():
            with self.subTest(category=expected_category):
                prediction = classify_question(question)
                self.assertEqual(prediction["predicted_category"], expected_category)
                self.assertGreaterEqual(prediction["confidence"], 0)
                self.assertLessEqual(prediction["confidence"], 1)
                self.assertEqual(
                    prediction["model_type"],
                    "TF-IDF + Logistic Regression",
                )

    def test_empty_and_excessively_long_questions_are_rejected(self):
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as empty_error:
            classify_question("   ")
        self.assertEqual(empty_error.exception.status_code, 422)

        with self.assertRaises(HTTPException) as long_error:
            classify_question("q" * 5001)
        self.assertEqual(long_error.exception.status_code, 422)

    def test_ambiguous_question_is_flagged_and_probability_is_a_model_output(self):
        prediction = classify_question(
            "I have a problem involving my landlord, salary, and bank account."
        )
        self.assertIn(prediction["predicted_category"], SUPPORTED_CATEGORIES)
        self.assertIsInstance(prediction["is_uncertain"], bool)
        self.assertTrue(prediction["is_uncertain"])
        self.assertTrue(0 <= prediction["confidence"] <= 1)

    def test_model_is_cached_and_missing_artifact_has_clear_error(self):
        from fastapi import HTTPException

        first_model = load_classifier()
        self.assertIs(first_model, load_classifier())

        load_classifier.cache_clear()
        with patch(
            "app.user.legal_query_classifier.MODEL_PATH",
            Path(tempfile.gettempdir()) / "missing-legal-query-model.joblib",
        ):
            with self.assertRaises(HTTPException) as missing_error:
                load_classifier()
        self.assertEqual(missing_error.exception.status_code, 503)
        self.assertIn("not trained", missing_error.exception.detail)

    def test_training_data_rejects_unsupported_category(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "questions.csv"
            with path.open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(["question", "category"])
                writer.writerows(
                    [
                        (f"sample question {index}", "Unlisted Category")
                        for index in range(5)
                    ]
                )

            with self.assertRaisesRegex(ValueError, "unsupported categories"):
                load_dataset(path)

    def test_training_data_rejects_insufficient_examples(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "questions.csv"
            with path.open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(["question", "category"])
                writer.writerow(["A landlord kept my deposit.", "Property Law"])
                writer.writerow(["My landlord changed the lock.", "Property Law"])
                writer.writerow(["A third property question.", "Property Law"])
            with self.assertRaisesRegex(ValueError, "at least 4"):
                load_dataset(path)

    def test_api_requires_authentication_and_returns_classification(self):
        with TestClient(app) as client:
            unauthenticated = client.post(
                "/api/v1/legal-query/classify",
                json={"question": "My landlord kept the rental deposit."},
            )
            self.assertIn(unauthenticated.status_code, (401, 403))

            app.dependency_overrides[
                legal_query_classification_routes.get_current_user_id
            ] = lambda: 41
            try:
                response = client.post(
                    "/api/v1/legal-query/classify",
                    json={"question": "My landlord kept the rental deposit."},
                    headers={"Authorization": "Bearer test-token"},
                )
            finally:
                app.dependency_overrides.clear()

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["predicted_category"], "Property Law")
        self.assertEqual(payload["model_type"], "TF-IDF + Logistic Regression")
        self.assertTrue(0 <= payload["confidence"] <= 1)

    def test_api_rejects_empty_and_overlong_questions(self):
        with TestClient(app) as client:
            app.dependency_overrides[
                legal_query_classification_routes.get_current_user_id
            ] = lambda: 41
            try:
                empty = client.post(
                    "/api/v1/legal-query/classify",
                    json={"question": "   "},
                    headers={"Authorization": "Bearer test-token"},
                )
                overlong = client.post(
                    "/api/v1/legal-query/classify",
                    json={"question": "x" * 5001},
                    headers={"Authorization": "Bearer test-token"},
                )
            finally:
                app.dependency_overrides.clear()

        self.assertEqual(empty.status_code, 422)
        self.assertEqual(overlong.status_code, 422)

    def test_consultation_submission_requires_authentication(self):
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/consultations",
                json={
                    "lawyer_id": 1,
                    "subject": "Property Law: consultation",
                    "description": "I need help with a rental issue.",
                    "contact_name": "Test User",
                    "contact_email": "test@example.com",
                    "contact_phone": "+1 555 010 0000",
                    "requested_date": "2026-11-01T00:00:00",
                },
            )

        self.assertIn(response.status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
