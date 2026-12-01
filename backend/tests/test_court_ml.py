from pathlib import Path

import pandas as pd

from app.services.court_ml import run_court_analyses


DEMO_DATASET = (
    Path(__file__).resolve().parents[2]
    / "datasets"
    / "court"
    / "court_admin_historical_case_dataset.csv"
)


def test_demo_dataset_runs_compatible_court_analyses():
    results = run_court_analyses(pd.read_csv(DEMO_DATASET, low_memory=False))
    by_key = {result["key"]: result for result in results}

    assert by_key["duration_random_forest"]["status"] == "ran"
    assert by_key["filing_time_random_forest"]["status"] == "ran"
    assert by_key["kmeans"]["status"] == "ran"
    assert by_key["time_series"]["status"] == "ran"
    assert by_key["correlation"]["status"] == "ran"
    assert by_key["justice_duration"]["status"] == "ran"
    assert "does not use or reproduce" in by_key["justice_duration"]["message"]
    assert by_key["duration_random_forest"]["metrics"]["testing_records"] > 0
    for key in ("duration_random_forest", "filing_time_random_forest"):
        metrics = by_key[key]["metrics"]
        assert metrics["estimator"] in {
            "RandomForestRegressor",
            "GradientBoostingRegressor",
            "DummyRegressor",
        }
        assert metrics["selection_mae_by_candidate"]
        assert (
            metrics["selection_mae_by_candidate"][metrics["estimator"]]
            == min(metrics["selection_mae_by_candidate"].values())
        )
        assert "median_baseline_mae" in metrics
    assert len(by_key["kmeans"]["data"]) == 3
    assert by_key["time_series"]["metrics"]["valid_filing_dates"] > 0
    assert all(not item["first"].startswith("female_") for item in by_key["correlation"]["data"])


def test_approved_upload_schema_runs_all_analyses_using_real_case_dates():
    filing_dates = pd.date_range("2022-01-01", periods=50, freq="30D")
    decision_dates = [
        (filing_dates[index] + pd.Timedelta(days=90 + index * 7)).date().isoformat()
        if index < 24
        else None
        for index in range(50)
    ]
    frame = pd.DataFrame(
        {
            "case_number": [f"CASE-{index}" for index in range(50)],
            "case_type": ["Civil", "Criminal", "Labour", "Family"] * 12 + ["Civil", "Criminal"],
            "court_name": ["Demo Court"] * 50,
            "status": ["disposed"] * 24 + ["pending"] * 26,
            "filing_date": filing_dates.date.astype(str),
            "decision_date": decision_dates,
            "case_duration_days": [
                90 + index * 7 if index < 24 else None
                for index in range(50)
            ],
        }
    )

    results = run_court_analyses(frame)
    by_key = {result["key"]: result for result in results}

    assert len(by_key) == 6
    assert all(result["status"] == "ran" for result in results)
    assert by_key["duration_random_forest"]["records"] == 24
    assert by_key["filing_time_random_forest"]["records"] == 24
    assert by_key["justice_duration"]["records"] == 24
    assert "does not use or reproduce" in by_key["justice_duration"]["message"]
    assert by_key["kmeans"]["metrics"]["duration_column"] == "duration_days"
    assert by_key["time_series"]["metrics"]["valid_decision_dates"] == 24
    assert by_key["correlation"]["metrics"]["numeric_columns"] >= 2


def test_court_models_use_provided_train_validation_test_partitions():
    frame = pd.DataFrame(
        {
            "case_number": [f"CASE-{index}" for index in range(60)],
            "case_type": ["Civil", "Criminal", "Family"] * 20,
            "case_duration_days": [
                90 + (index % 10) * 30 for index in range(60)
            ],
            "split": ["train"] * 36 + ["validation"] * 12 + ["test"] * 12,
        }
    )

    results = run_court_analyses(frame)
    by_key = {result["key"]: result for result in results}

    for key in ("duration_random_forest", "filing_time_random_forest"):
        metrics = by_key[key]["metrics"]
        assert metrics["selection_method"] == "provided_train_validation_test_split"
        assert metrics["selection_training_records"] == 36
        assert metrics["selection_validation_records"] == 12
        assert metrics["training_records"] == 48
        assert metrics["testing_records"] == 12
        assert "split" not in metrics["features_used"].split(", ")


def test_unavailable_model_inputs_are_reported_without_fake_results():
    results = run_court_analyses(pd.DataFrame({"case_number": ["A-1"]}))

    assert all(result["status"] == "blocked" for result in results)
    assert all(result["metrics"] == {} and result["data"] == [] for result in results)
