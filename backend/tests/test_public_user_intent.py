import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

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

        self.assertEqual(len(utterances), 80)
        self.assertEqual(set(intents), set(SUPPORTED_INTENTS))
        self.assertTrue(all(count == 20 for count in (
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
            self.assertEqual(report["dataset"]["size"], 80)
            self.assertEqual(report["dataset"]["training_size"], 60)
            self.assertEqual(report["dataset"]["testing_size"], 20)
            self.assertEqual(sum(sum(row) for row in (
                report["model"]["confusion_matrix"]["values"]
            )), 20)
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
                "is_uncertain": False,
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

    def test_intent_endpoint_translates_the_selected_language_before_classifying(self):
        with (
            patch.object(
                legal_query_classification_routes,
                "translate_legal_question_to_english",
                new=AsyncMock(return_value="Find a lawyer for a property dispute."),
            ) as translate,
            patch.object(
                legal_query_classification_routes,
                "classify_user_intent",
                return_value={
                    "intent": "Lawyer Search",
                    "is_uncertain": False,
                    "model_type": "TF-IDF + Logistic Regression",
                    "training_data_notice": "Experimental seed model.",
                },
            ) as classify,
        ):
            with TestClient(app) as client:
                response = client.post(
                    "/api/v1/legal-query/intent",
                    json={"utterance": "ಕಾನೂನು ವಕೀಲರನ್ನು ಹುಡುಕಿ", "language": "Kannada"},
                )

        self.assertEqual(response.status_code, 200)
        translate.assert_awaited_once_with("ಕಾನೂನು ವಕೀಲರನ್ನು ಹುಡುಕಿ", "Kannada")
        classify.assert_called_once_with("Find a lawyer for a property dispute.")

    def test_seed_model_distinguishes_property_information_from_service_intents(self):
        from app.user.public_user_intent import classify_user_intent

        examples = {
            "I want to case on my flat owner.": "Legal Information",
            "What legal options do I have if my flat owner keeps the deposit?": "Legal Information",
            "Find me a lawyer who handles property disputes.": "Lawyer Search",
            "I want to book a consultation with a property lawyer.": "Consultation Request",
        }

        for utterance, expected_intent in examples.items():
            with self.subTest(utterance=utterance):
                result = classify_user_intent(utterance)
                self.assertEqual(result["intent"], expected_intent)

    def test_selected_non_english_language_does_not_translate_english_input(self):
        with (
            patch.object(
                legal_query_classification_routes,
                "translate_legal_question_to_english",
                new=AsyncMock(),
            ) as translate,
            patch.object(
                legal_query_classification_routes,
                "classify_user_intent",
                return_value={"intent": "Lawyer Search"},
            ) as classify,
            TestClient(app) as client,
        ):
            response = client.post(
                "/api/v1/legal-query/intent",
                json={
                    "utterance": "Find a lawyer for my property dispute.",
                    "language": "Kannada",
                },
            )

        self.assertEqual(response.status_code, 200)
        translate.assert_not_awaited()
        classify.assert_called_once_with("Find a lawyer for my property dispute.")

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
