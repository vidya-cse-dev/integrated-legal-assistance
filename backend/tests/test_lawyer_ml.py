from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

from app.lawyer.ml.category_model import train_category_model
from app.lawyer.ml.duration_model import train_duration_model
from app.lawyer.ml.outcome_model import analyze_outcomes
from app.lawyer.ml.predict import predict_case_category, predict_case_duration
from app.lawyer.ml.preprocessing import (
    DEFAULT_CASE_DATASET,
    prepare_case_data,
)


class LawyerMLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases, cls.report = prepare_case_data(
            as_of_date=date(2026, 11, 10)
        )

    def test_preprocessing_derives_nonnegative_duration_and_excludes_future(self):
        self.assertEqual(len(self.cases), 1000)
        self.assertEqual(self.report["exact_duplicate_rows_removed"], 0)
        self.assertEqual(self.report["conflicting_duplicate_id_rows_removed"], 0)
        self.assertEqual(self.report["future_decision_dates"], 127)
        self.assertEqual(self.report["duration_training_rows"], 379)
        eligible = self.cases.loc[self.cases["duration_training_eligible"]]
        self.assertTrue(eligible["duration_days"].ge(0).all())
        self.assertTrue(eligible["decision_date"].le("2026-11-10").all())
        self.assertNotIn("actual_case_duration_months", self.cases.columns)
        self.assertNotIn("lawyer_id", self.cases.columns)

    def test_duplicate_source_files_deduplicate_by_case_id(self):
        cases, report = prepare_case_data(
            [DEFAULT_CASE_DATASET, DEFAULT_CASE_DATASET],
            as_of_date=date(2026, 11, 10),
        )
        self.assertEqual(len(cases), 1000)
        self.assertEqual(report["exact_duplicate_rows_removed"], 1000)
        self.assertEqual(cases["case_id"].nunique(), 1000)

    def test_preprocessing_reports_invalid_dates_without_filling_them(self):
        source = pd.read_csv(DEFAULT_CASE_DATASET, low_memory=False)
        source.loc[0, "filing_date"] = "not-a-date"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "case_data.csv"
            source.to_csv(path, index=False)
            cases, report = prepare_case_data(
                [path],
                as_of_date=date(2026, 11, 10),
            )
        self.assertEqual(report["invalid_filing_dates"], 1)
        invalid_case = cases.loc[cases["case_id"] == "CC0001"].iloc[0]
        self.assertTrue(pd.isna(invalid_case["filing_date"]))
        self.assertFalse(invalid_case["duration_training_eligible"])

    def test_models_evaluate_and_predict_with_unknown_or_missing_inputs(self):
        with TemporaryDirectory() as directory:
            duration_path = Path(directory) / "duration.joblib"
            category_path = Path(directory) / "category.joblib"
            duration_metrics, _ = train_duration_model(
                self.cases,
                model_path=duration_path,
            )
            category_result = train_category_model(
                self.cases,
                model_path=category_path,
            )

            self.assertTrue(duration_path.is_file())
            self.assertIsNotNone(category_result)
            self.assertIsNotNone(category_result[1])
            self.assertEqual(duration_metrics["target_unit"], "days")
            self.assertIn("mae_days", duration_metrics)
            self.assertIn("rmse_days", duration_metrics)
            self.assertIn("r2", duration_metrics)
            self.assertIn(
                duration_metrics["selected_model"],
                {
                    "RandomForestRegressor",
                    "GradientBoostingRegressor",
                    "DummyRegressor",
                },
            )
            self.assertEqual(
                duration_metrics["selection_metric"],
                "training-only cross-validated MAE",
            )
            self.assertEqual(
                set(duration_metrics["selection_cv_mae_days"]),
                {
                    "RandomForestRegressor",
                    "GradientBoostingRegressor",
                    "DummyRegressor",
                },
            )
            self.assertEqual(
                duration_metrics["beats_median_baseline"],
                duration_metrics["mae_days"]
                < duration_metrics["median_baseline"]["mae_days"],
            )
            self.assertNotIn("decision_date", duration_metrics["features"])
            self.assertIn("feature_importance", duration_metrics)

            category_metrics = category_result[0]
            self.assertTrue(category_metrics["supported"])
            self.assertEqual(category_metrics["class_count"], 12)
            self.assertEqual(len(category_metrics["confusion_matrix"]), 12)
            self.assertEqual(len(category_metrics["confusion_matrix"][0]), 12)
            self.assertIn("precision_macro", category_metrics)
            self.assertIn("recall_macro", category_metrics)
            self.assertIn("f1_macro", category_metrics)
            self.assertIn("majority_baseline_accuracy", category_metrics)
            self.assertEqual(
                category_metrics["prediction_ready"],
                category_metrics["accuracy"]
                > category_metrics["majority_baseline_accuracy"],
            )

            duration_prediction = predict_case_duration(
                {"filing_date": "2024-01-15"},
                model_path=duration_path,
            )
            self.assertGreaterEqual(
                duration_prediction["estimated_duration_days"],
                0,
            )
            self.assertEqual(duration_prediction["unit"], "days")
            self.assertIn("exploratory", duration_prediction["notice"].casefold())
            self.assertIn("r2", duration_prediction["evaluation"])

            category_prediction = predict_case_category(
                {
                    "case_complexity": "unseen complexity",
                    "court_level": None,
                    "jurisdiction": "Unknown jurisdiction",
                    "court_type": "Unknown court",
                },
                model_path=category_path,
            )
            self.assertIn(
                category_prediction["predicted_category"],
                category_metrics["class_counts"],
            )
            self.assertEqual(
                category_prediction["prediction_ready"],
                category_metrics["prediction_ready"],
            )

    def test_invalid_date_and_missing_duration_date_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "valid date"):
            from app.lawyer.ml.predict import _duration_features

            _duration_features({"filing_date": "not-a-date"})
        with self.assertRaisesRegex(ValueError, "filing_date is required"):
            from app.lawyer.ml.predict import _duration_features

            _duration_features({})

    def test_outcome_prediction_is_disabled_for_inconsistent_labels(self):
        result = analyze_outcomes(self.cases)
        self.assertFalse(result["prediction_supported"])
        self.assertGreater(result["status_resolution_disagreements"], 0)
        self.assertIn("Disposed", result["resolution_type_counts"])

    def test_unknown_model_path_is_reported(self):
        with self.assertRaises(FileNotFoundError):
            predict_case_duration(
                {"filing_date": "2024-01-15"},
                model_path=Path("missing-lawyer-duration-model.joblib"),
            )


if __name__ == "__main__":
    unittest.main()
