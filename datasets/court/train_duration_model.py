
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
from sklearn.preprocessing import OneHotEncoder, StandardScaler

BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "court_admin_historical_case_dataset.csv"
MODEL_DIR = BASE_DIR / "models"
MODEL_DIR.mkdir(exist_ok=True)

TARGET = "actual_case_duration_months"

# Only use information that can reasonably be available when making an estimate.
NUMERIC_FEATURES = [
    "case_age_months",
    "number_of_hearings",
    "number_of_adjournments",
    "document_count",
]

CATEGORICAL_FEATURES = [
    "case_complexity",
    "case_category",
    "case_stage",
    "hearing_frequency",
    "case_activity_frequency",
]

df = pd.read_csv(DATASET_PATH)

# The target must be an observed, numeric, positive duration.
df[TARGET] = pd.to_numeric(df[TARGET], errors="coerce")
df = df.dropna(subset=[TARGET])
df = df[df[TARGET] > 0].copy()

features = NUMERIC_FEATURES + CATEGORICAL_FEATURES
X = df[features]
y = df[TARGET]

numeric_pipeline = Pipeline([
    ("imputer", SimpleImputer(strategy="median")),
])

categorical_pipeline = Pipeline([
    ("imputer", SimpleImputer(strategy="most_frequent")),
    ("encoder", OneHotEncoder(handle_unknown="ignore")),
])

preprocessor = ColumnTransformer([
    ("numeric", numeric_pipeline, NUMERIC_FEATURES),
    ("categorical", categorical_pipeline, CATEGORICAL_FEATURES),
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

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

model.fit(X_train, y_train)
predictions = model.predict(X_test)

mae = mean_absolute_error(y_test, predictions)
rmse = mean_squared_error(y_test, predictions) ** 0.5
r2 = r2_score(y_test, predictions)

model_path = MODEL_DIR / "random_forest_duration.joblib"
report_path = MODEL_DIR / "duration_model_report.json"

dump(model, model_path)

report = {
    "algorithm": "Random Forest Regression",
    "dataset": DATASET_PATH.name,
    "eligible_records": int(len(df)),
    "training_records": int(len(X_train)),
    "testing_records": int(len(X_test)),
    "features": features,
    "target": TARGET,
    "mae_months": round(float(mae), 3),
    "rmse_months": round(float(rmse), 3),
    "r2": round(float(r2), 3),
    "random_state": 42,
    "sklearn_version": sklearn.__version__,
    "model_file": model_path.name,
    "limitations": [
        "Results depend on the quality and representativeness of the supplied dataset.",
        "Case age and current activity features may overlap with the duration target.",
        "Random train/test split is an initial baseline, not a time-based validation.",
        "Predictions are estimates, not guarantees of case outcomes.",
    ],
}

report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

print("Random Forest training completed.")
print(f"Eligible records: {len(df)}")
print(f"Training records: {len(X_train)}")
print(f"Testing records: {len(X_test)}")
print(f"MAE: {mae:.2f} months")
print(f"RMSE: {rmse:.2f} months")
print(f"R²: {r2:.3f}")
print(f"Model saved to: {model_path}")
print(f"Report saved to: {report_path}")

from sklearn.inspection import permutation_importance

importance = permutation_importance(
    model,
    X_test,
    y_test,
    n_repeats=10,
    random_state=42,
    scoring="neg_mean_absolute_error",
    n_jobs=-1,
)

print("\nFEATURE IMPORTANCE (permutation)")
results = sorted(
    zip(features, importance.importances_mean),
    key=lambda item: item[1],
    reverse=True,
)

for feature, score in results:
    print(f"{feature}: {score:.4f}")
