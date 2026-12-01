import hashlib
import json
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.update(
    {
        "JWT_SECRET": "public-user-ml-test-secret-at-least-32-bytes",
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
from app.user.legal_query_classifier import MODEL_PATH
from scripts.evaluate_public_user_ml import evaluate_classifier
from scripts.train_legal_query_classifier import (
    DEFAULT_DATASET,
    RANDOM_STATE,
    TEST_SIZE,
    load_dataset,
)

app = FastAPI()
app.include_router(legal_query_classification_routes.router)


class PublicUserMLEvaluationTests(unittest.TestCase):
    def test_evaluation_saves_real_metrics_without_replacing_model(self):
        model_hash_before = hashlib.sha256(MODEL_PATH.read_bytes()).hexdigest()
        questions, categories = load_dataset(DEFAULT_DATASET)
        expected_test_size = math.ceil(len(questions) * TEST_SIZE)
        expected_training_size = len(questions) - expected_test_size

        with tempfile.TemporaryDirectory() as directory:
            report_path, report = evaluate_classifier(
                report_directory=Path(directory),
            )

            self.assertTrue(report_path.is_file())
            self.assertTrue(report_path.with_suffix(".svg").is_file())
            self.assertEqual(report["dataset"]["size"], len(questions))
            self.assertEqual(report["dataset"]["training_size"], expected_training_size)
            self.assertEqual(report["dataset"]["testing_size"], expected_test_size)
            self.assertEqual(
                report["dataset"]["provenance"],
                "Synthetic starter examples; not real-world observations.",
            )
            accuracy = report["models"][0]["accuracy"]
            self.assertTrue(math.isfinite(accuracy))
            self.assertGreaterEqual(accuracy, 0.0)
            self.assertLessEqual(accuracy, 1.0)
            self.assertEqual(report["dataset"]["path"], DEFAULT_DATASET.resolve().relative_to(
                Path(__file__).resolve().parents[2]
            ).as_posix())
            self.assertEqual(
                report["dataset"]["version"],
                f"sha256:{hashlib.sha256(DEFAULT_DATASET.read_bytes()).hexdigest()}",
            )
            self.assertEqual(report["evaluation"]["test_fraction"], TEST_SIZE)
            self.assertEqual(report["evaluation"]["random_state"], RANDOM_STATE)
            self.assertEqual(json.loads(report_path.read_text())["schema_version"], 1)

        self.assertEqual(
            hashlib.sha256(MODEL_PATH.read_bytes()).hexdigest(),
            model_hash_before,
        )

    def test_evaluation_report_requires_admin_authentication(self):
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "classification-test.json"
            report_path.write_text('{"schema_version": 1}', encoding="utf-8")
            with patch.object(
                legal_query_classification_routes,
                "EVALUATION_REPORT_DIRECTORY",
                Path(directory),
            ):
                with TestClient(app) as client:
                    response = client.get(
                        "/api/v1/legal-query/evaluation-report",
                    )

        self.assertIn(response.status_code, (401, 403))

    def test_admin_can_read_latest_evaluation_report(self):
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "classification-test.json"
            report_path.write_text('{"schema_version": 1}', encoding="utf-8")
            with patch.object(
                legal_query_classification_routes,
                "EVALUATION_REPORT_DIRECTORY",
                Path(directory),
            ):
                app.dependency_overrides[
                    legal_query_classification_routes.require_admin
                ] = lambda: None
                try:
                    with TestClient(app) as client:
                        response = client.get(
                            "/api/v1/legal-query/evaluation-report",
                        )
                finally:
                    app.dependency_overrides.clear()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"schema_version": 1})


if __name__ == "__main__":
    unittest.main()
