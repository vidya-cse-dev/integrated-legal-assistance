
import json
from pathlib import Path

import pandas as pd
import sklearn
from joblib import dump
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.dummy import DummyRegressor

BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "court_admin_historical_case_dataset.csv"
MODEL_DIR = BASE_DIR / "models"
MODEL_DIR.mkdir(exist_ok=True)

TARGET = "actual_case_duration_months"

FEATURES = [
    "case_category",
    "case_sub_category",
    "case_complexity",
    "court_level",
    "jurisdiction",
    "court_type",
]

df = pd.read_csv(DATASET_PATH)
df[TARGET] = pd.to_numeric(df[TARGET], errors="coerce")

# Keep only cases with a valid, positive final duration.
df = df.dropna(subset=[TARGET])
df = df[df[TARGET] > 0].copy()

X = df[FEATURES]
y = df[TARGET]

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

preprocessor = ColumnTransformer([
    (
        "categorical",
        Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore")),
        ]),
        FEATURES,
    ),
])

model = Pipeline([
    ("preprocessor", preprocessor),
    ("regressor", RandomForestRegressor(
        n_estimators=300,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=-1,
    )),
])

# Baseline: predict the training-set mean for every test case.
baseline = DummyRegressor(strategy="mean")
baseline.fit(X_train, y_train)

model.fit(X_train, y_train)
predictions = model.predict(X_test)
baseline_predictions = baseline.predict(X_test)

def evaluate(actual, predicted):
    return {
        "mae_months": round(float(mean_absolute_error(actual, predicted)), 3),
        "rmse_months": round(float(mean_squared_error(actual, predicted) ** 0.5), 3),
        "r2": round(float(r2_score(actual, predicted)), 3),
    }

report = {
    "model": "Random Forest Regression",
    "prediction_point": "Case filing",
    "dataset": DATASET_PATH.name,
    "eligible_records": int(len(df)),
    "training_records": int(len(X_train)),
    "testing_records": int(len(X_test)),
    "features": FEATURES,
    "target": TARGET,
    "random_forest": evaluate(y_test, predictions),
    "mean_baseline": evaluate(y_test, baseline_predictions),
    "sklearn_version": sklearn.__version__,
    "limitations": [
        "Experimental model; not yet validated for real-world court cases.",
        "Selected features must genuinely be available at filing time.",
        "Final duration labels include Disposed, Settled and Withdrawn cases.",
        "Random split is an initial evaluation, not temporal validation.",
    ],
}

dump(model, MODEL_DIR / "filing_duration_random_forest.joblib")
(MODEL_DIR / "filing_duration_report.json").write_text(
    json.dumps(report, indent=2),
    encoding="utf-8",
)

print(json.dumps(report, indent=2))
print("\nSaved filing-time model and evaluation report in:", MODEL_DIR)
