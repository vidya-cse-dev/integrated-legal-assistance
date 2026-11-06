import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.update(
    {
        "JWT_SECRET": "public-user-intent-test-secret-at-least-32-bytes",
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
from app.user.public_user_intent import (
    SEED_DATASET_PATH,
    SUPPORTED_INTENTS,
    load_seed_dataset,
)
from scripts.train_public_user_intent import train_and_evaluate

app = FastAPI()
app.include_router(legal_query_classification_routes.router)


class PublicUserIntentTests(unittest.TestCase):
    def test_seed_data_is_separate_and_stratified_for_every_intent(self):
        utterances, intents = load_seed_dataset()

        self.assertEqual(len(utterances), 48)
        self.assertEqual(set(intents), set(SUPPORTED_INTENTS))
        self.assertTrue(all(count == 12 for count in (
            intents.count(intent) for intent in SUPPORTED_INTENTS
        )))

    def test_training_saves_a_real_held_out_evaluation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model_path = root / "intent-model.joblib"
            report_path, report = train_and_evaluate(
                dataset_path=SEED_DATASET_PATH,
                model_path=model_path,
                report_directory=root / "reports",
            )

            self.assertTrue(model_path.is_file())
            self.assertTrue(report_path.is_file())
            self.assertTrue(report_path.with_suffix(".svg").is_file())
            self.assertEqual(report["dataset"]["size"], 48)
            self.assertEqual(report["dataset"]["training_size"], 36)
            self.assertEqual(report["dataset"]["testing_size"], 12)
            self.assertEqual(sum(sum(row) for row in (
                report["model"]["confusion_matrix"]["values"]
            )), 12)
            self.assertGreaterEqual(report["model"]["accuracy"], 0)
            self.assertLessEqual(report["model"]["accuracy"], 1)
            self.assertIn("not real user data", report["dataset"]["provenance"])
            with self.assertRaises(FileExistsError):
                train_and_evaluate(
                    dataset_path=SEED_DATASET_PATH,
                    model_path=model_path,
                    report_directory=root / "reports",
                )

    def test_intent_endpoint_is_public_and_returns_prediction_metadata(self):
        with patch.object(
            legal_query_classification_routes,
            "classify_user_intent",
            return_value={
                "intent": "Lawyer Search",
                "model_type": "TF-IDF + Logistic Regression",
                "training_data_notice": "Experimental seed model.",
            },
        ) as classify:
            with TestClient(app) as client:
                response = client.post(
                    "/api/v1/legal-query/intent",
                    json={"utterance": "Find a lawyer near me."},
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["intent"], "Lawyer Search")
        classify.assert_called_once_with("Find a lawyer near me.")

    def test_intent_evaluation_report_requires_admin_authentication(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(
                legal_query_classification_routes,
                "INTENT_EVALUATION_REPORT_DIRECTORY",
                Path(directory),
            ):
                with TestClient(app) as client:
                    response = client.get(
                        "/api/v1/legal-query/intent/evaluation-report",
                    )

        self.assertIn(response.status_code, (401, 403))

    def test_admin_can_read_latest_intent_evaluation_report(self):
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "intent-test.json"
            report_path.write_text('{"schema_version": 1}', encoding="utf-8")
            with patch.object(
                legal_query_classification_routes,
                "INTENT_EVALUATION_REPORT_DIRECTORY",
                Path(directory),
            ):
                app.dependency_overrides[
                    legal_query_classification_routes.require_admin
                ] = lambda: None
                try:
                    with TestClient(app) as client:
                        response = client.get(
                            "/api/v1/legal-query/intent/evaluation-report",
                        )
                finally:
                    app.dependency_overrides.clear()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"schema_version": 1})


if __name__ == "__main__":
    unittest.main()
