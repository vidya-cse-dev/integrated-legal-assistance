import tempfile
import unittest
from pathlib import Path

from scripts.train_legal_query_classifier import (
    DEFAULT_DATASET,
    train_and_evaluate,
)


class LegalQueryTrainingTests(unittest.TestCase):
    def test_training_saves_a_model_refit_on_all_labeled_examples(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model_path = root / "new-classifier.joblib"
            report_path = root / "training-report.json"
            metrics = train_and_evaluate(
                DEFAULT_DATASET,
                model_path,
                report_path,
            )

            self.assertTrue(model_path.is_file())
            self.assertTrue(report_path.is_file())
            self.assertEqual(metrics["total_examples"], 684)
            self.assertEqual(metrics["training_examples"], 513)
            self.assertEqual(metrics["test_examples"], 171)
            self.assertEqual(metrics["production_model_training_examples"], 684)
            self.assertIn("version", metrics["model"])

    def test_training_refuses_to_replace_an_existing_model_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            model_path = Path(directory) / "existing-model.joblib"
            model_path.write_bytes(b"preserve me")

            with self.assertRaises(FileExistsError):
                train_and_evaluate(
                    DEFAULT_DATASET,
                    model_path,
                    Path(directory) / "report.json",
                )

            self.assertEqual(model_path.read_bytes(), b"preserve me")


if __name__ == "__main__":
    unittest.main()
