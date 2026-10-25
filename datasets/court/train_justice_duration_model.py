
import json
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

warnings.filterwarnings("ignore")

# --------------------------------------------------
# 1. Paths and configuration
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "cleaned" / "justice_2018_training_candidate.csv"
MODEL_DIR = BASE_DIR / "models"

MODEL_DIR.mkdir(parents=True, exist_ok=True)

MODEL_FILE = MODEL_DIR / "justice_duration_random_forest.joblib"
REPORT_FILE = MODEL_DIR / "justice_duration_model_report.json"

TARGET = "duration_days"
SAMPLE_SIZE = 50_000
TEST_SIZE = 0.20
RANDOM_STATE = 42

# Only features available in the source dataset are used.
# Filing and decision dates, case IDs, disposition labels and duration
# review flags are intentionally excluded.
CATEGORICAL_FEATURES = [
    "state_code",
    "type_name",
    "purpose_name",
    "female_defendant",
    "female_petitioner",
]

# --------------------------------------------------
# 2. Validate and load data
# --------------------------------------------------

def main():
    if not DATA_FILE.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATA_FILE}"
        )

    print("=" * 55)
    print("JUSTICE CASE DURATION MODEL")
    print("=" * 55)

    print("\nLoading candidate dataset...")

    df = pd.read_csv(
        DATA_FILE,
        usecols=CATEGORICAL_FEATURES + [TARGET],
    )

    df[TARGET] = pd.to_numeric(
        df[TARGET], errors="coerce"
    )

    df = df.dropna(subset=[TARGET])

    df = df[
        np.isfinite(df[TARGET])
        & (df[TARGET] >= 0)
    ].copy()

    print(f"Usable records: {len(df):,}")
    print(
        "Zero-day percentage: "
        f"{df[TARGET].eq(0).mean() * 100:.2f}%"
    )

    # --------------------------------------------------
    # 3. Sample for faster experimentation
    # --------------------------------------------------

    if len(df) > SAMPLE_SIZE:
        df = df.sample(
            n=SAMPLE_SIZE,
            random_state=RANDOM_STATE,
        )

    X = df[CATEGORICAL_FEATURES].copy()
    y = df[TARGET].astype(float)

    for column in CATEGORICAL_FEATURES:
        X[column] = (
            X[column]
            .astype("string")
            .fillna("Missing")
            .astype(str)
        )

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
    )

    print(f"Sample size: {len(df):,}")
    print(f"Training records: {len(X_train):,}")
    print(f"Test records: {len(X_test):,}")

    # --------------------------------------------------
    # 4. Preprocessing
    # --------------------------------------------------

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "categorical",
                Pipeline([
                    (
                        "imputer",
                        SimpleImputer(
                            strategy="most_frequent"
                        ),
                    ),
                    (
                        "encoder",
                        OneHotEncoder(
                            handle_unknown="infrequent_if_exist",
                            min_frequency=20,
                            sparse_output=True,
                        ),
                    ),
                ]),
                CATEGORICAL_FEATURES,
            ),
        ],
        remainder="drop",
    )

    # --------------------------------------------------
    # 5. Build and train Random Forest
    # --------------------------------------------------

    model = Pipeline([
        ("preprocessing", preprocessor),
        (
            "regressor",
            RandomForestRegressor(
                n_estimators=30,
                min_samples_leaf=10,
                max_features=0.8,
                n_jobs=-1,
                random_state=RANDOM_STATE,
            ),
        ),
    ])

    print("\nTraining Random Forest...")
    model.fit(X_train, y_train)
    print("Training completed.")

    predictions = np.maximum(
        model.predict(X_test), 0
    )

    # --------------------------------------------------
    # 6. Train a simple baseline
    # --------------------------------------------------

    print("Evaluating median baseline...")

    baseline = DummyRegressor(strategy="median")

    baseline.fit(
        np.zeros((len(y_train), 1)),
        y_train,
    )

    baseline_predictions = baseline.predict(
        np.zeros((len(y_test), 1))
    )

    # --------------------------------------------------
    # 7. Calculate evaluation metrics
    # --------------------------------------------------

    def calculate_metrics(actual, predicted):
        return {
            "MAE_days": round(
                float(
                    mean_absolute_error(
                        actual, predicted
                    )
                ),
                3,
            ),
            "RMSE_days": round(
                float(
                    np.sqrt(
                        mean_squared_error(
                            actual, predicted
                        )
                    )
                ),
                3,
            ),
            "R2": round(
                float(
                    r2_score(actual, predicted)
                ),
                4,
            ),
        }

    rf_metrics = calculate_metrics(
        y_test, predictions
    )

    baseline_metrics = calculate_metrics(
        y_test, baseline_predictions
    )

    # --------------------------------------------------
    # 8. Save report and trained pipeline
    # --------------------------------------------------

    report = {
        "dataset": str(DATA_FILE),
        "target": TARGET,
        "target_unit": "days",
        "sample_size": int(len(df)),
        "train_size": int(len(X_train)),
        "test_size": int(len(X_test)),
        "random_state": RANDOM_STATE,
        "features": CATEGORICAL_FEATURES,
        "zero_day_percentage": round(
            float(y.eq(0).mean() * 100), 2
        ),
        "random_forest": rf_metrics,
        "median_baseline": baseline_metrics,
        "better_than_baseline_by_mae": (
            rf_metrics["MAE_days"]
            < baseline_metrics["MAE_days"]
        ),
        "limitations": [
            "Preliminary experiment using a random sample.",
            "Dataset contains a high proportion of zero-day durations.",
            "Records describe historical case outcomes, not case snapshots over time.",
            "This model does not estimate remaining duration for active cases.",
            "Random train-test splitting does not establish future-year generalization.",
            "Evaluate data quality and temporal performance before production use.",
        ],
    }

    joblib.dump(model, MODEL_FILE)

    REPORT_FILE.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    # --------------------------------------------------
    # 9. Display results
    # --------------------------------------------------

    print("\n" + "=" * 55)
    print("EVALUATION RESULTS")
    print("=" * 55)

    print("\nRandom Forest:")
    print(json.dumps(rf_metrics, indent=2))

    print("\nMedian baseline:")
    print(json.dumps(baseline_metrics, indent=2))

    print(
        "\nRandom Forest better than baseline by MAE:",
        report["better_than_baseline_by_mae"],
    )

    print("\nSaved model:")
    print(MODEL_FILE)

    print("\nSaved evaluation report:")
    print(REPORT_FILE)

    print("\nExperiment completed.")


if __name__ == "__main__":
    main()
