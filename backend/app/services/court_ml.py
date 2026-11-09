from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

MAX_MODEL_RECORDS = 20_000
MIN_TRAINING_RECORDS = 20
RANDOM_STATE = 42

REGRESSION_MODELS = {
    "duration_random_forest": {
        "target": "actual_case_duration_months",
        "numeric": [
            "case_age_months",
            "number_of_hearings",
            "number_of_adjournments",
            "document_count",
        ],
        "categorical": [
            "case_complexity",
            "case_category",
            "case_stage",
            "hearing_frequency",
            "case_activity_frequency",
        ],
        "unit": "months",
    },
    "filing_time_random_forest": {
        "target": "actual_case_duration_months",
        "numeric": [],
        "categorical": [
            "case_category",
            "case_sub_category",
            "case_complexity",
            "court_level",
            "jurisdiction",
            "court_type",
        ],
        "unit": "months",
    },
    "justice_duration": {
        "target": "duration_days",
        "numeric": [],
        "categorical": [
            "state_code",
            "type_name",
            "purpose_name",
            "female_defendant",
            "female_petitioner",
        ],
        "unit": "days",
    },
}


def _blocked(key: str, message: str, records: int = 0) -> dict[str, Any]:
    return {
        "key": key,
        "status": "blocked",
        "records": records,
        "message": message,
        "metrics": {},
        "data": [],
    }


def _limited_frame(frame: pd.DataFrame) -> pd.DataFrame:
    normalized = frame.copy()
    normalized.columns = [str(column).strip().casefold() for column in normalized.columns]
    if len(normalized) > MAX_MODEL_RECORDS:
        normalized = normalized.sample(n=MAX_MODEL_RECORDS, random_state=RANDOM_STATE)
    if "duration_days" not in normalized:
        duration_column = next(
            (name for name in ("case_duration_days", "duration") if name in normalized),
            None,
        )
        if duration_column:
            normalized["duration_days"] = pd.to_numeric(
                normalized[duration_column], errors="coerce"
            )
        elif "filing_date" in normalized:
            decision_column = next(
                (name for name in ("decision_date", "disposal_date") if name in normalized),
                None,
            )
            if decision_column:
                filing_dates = pd.to_datetime(normalized["filing_date"], errors="coerce")
                decision_dates = pd.to_datetime(normalized[decision_column], errors="coerce")
                normalized["duration_days"] = (decision_dates - filing_dates).dt.days
    if "actual_case_duration_months" not in normalized and "duration_days" in normalized:
        normalized["actual_case_duration_months"] = (
            pd.to_numeric(normalized["duration_days"], errors="coerce") / 30.4375
        )
    if "filing_date" in normalized:
        filing_dates = pd.to_datetime(normalized["filing_date"], errors="coerce")
        normalized["filing_year"] = filing_dates.dt.year
        normalized["filing_month"] = filing_dates.dt.month
    return normalized.reset_index(drop=True)


def _run_regression(frame: pd.DataFrame, key: str, spec: dict[str, Any]) -> dict[str, Any]:
    configured_features = spec["numeric"] + spec["categorical"]
    available_configured = [name for name in configured_features if name in frame]
    target = spec["target"]
    if target not in frame:
        return _blocked(key, f"A usable {target} target or case-duration dates are required.")

    adaptive_candidates = [
        "case_type",
        "case_category",
        "case_sub_category",
        "case_complexity",
        "case_stage",
        "hearing_frequency",
        "case_activity_frequency",
        "court_level",
        "jurisdiction",
        "court_type",
        "state_code",
        "type_name",
        "purpose_name",
        "court_name",
        "filing_year",
        "filing_month",
    ]
    features = available_configured or [
        name for name in adaptive_candidates if name in frame
    ]
    features = [
        name for name in features
        if frame[name].nunique(dropna=True) > 1
    ]
    if not features:
        return _blocked(
            key,
            "A varying, non-identifier case feature and a usable duration target are required.",
        )
    adaptive = features != configured_features

    working = frame[features + [target]].copy()
    working[target] = pd.to_numeric(working[target], errors="coerce")
    working = working.replace([np.inf, -np.inf], np.nan).dropna(subset=[target])
    working = working[working[target] > 0]
    if len(working) < MIN_TRAINING_RECORDS:
        return _blocked(
            key,
            f"At least {MIN_TRAINING_RECORDS} records with a positive target are required; "
            f"found {len(working)}.",
            len(working),
        )

    X = working[features].copy()
    y = working[target].astype(float)
    numeric_features = [
        name for name in features
        if name in spec["numeric"] or name in {"filing_year", "filing_month"}
    ]
    categorical_features = [name for name in features if name not in numeric_features]
    for column in numeric_features:
        X[column] = pd.to_numeric(X[column], errors="coerce")
    for column in categorical_features:
        X[column] = X[column].astype("string").fillna("Missing").astype(str)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=RANDOM_STATE
    )
    transformers = []
    if numeric_features:
        transformers.append(
            (
                "numeric",
                Pipeline([("imputer", SimpleImputer(strategy="median"))]),
                numeric_features,
            )
        )
    if categorical_features:
        transformers.append(
            (
                "categorical",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        ("encoder", OneHotEncoder(handle_unknown="ignore")),
                    ]
                ),
                categorical_features,
            )
        )
    model = Pipeline(
        [
            ("preprocessor", ColumnTransformer(transformers)),
            (
                "regressor",
                RandomForestRegressor(
                    n_estimators=100,
                    min_samples_leaf=2,
                    random_state=RANDOM_STATE,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    model.fit(X_train, y_train)
    predictions = model.predict(X_test)
    baseline_prediction = float(y_train.mean())
    return {
        "key": key,
        "status": "ran",
        "records": len(working),
        "message": (
            (
                "Adapted evaluation using available case fields. "
                + (
                    "This does not use or reproduce the separately trained Justice-source model. "
                    if key == "justice_duration"
                    else ""
                )
            )
            if adaptive
            else ""
        ) + (
            f"Evaluated on a held-out test split in {spec['unit']}. "
            "This is a historical duration estimate, not a prediction of remaining time "
            "for an active case."
        ),
        "metrics": {
            "training_records": len(X_train),
            "testing_records": len(X_test),
            "features_used": ", ".join(features),
            "mae": round(float(mean_absolute_error(y_test, predictions)), 3),
            "rmse": round(float(np.sqrt(mean_squared_error(y_test, predictions))), 3),
            "r2": round(float(r2_score(y_test, predictions)), 3),
            "mean_baseline_mae": round(
                float(mean_absolute_error(y_test, np.full(len(y_test), baseline_prediction))),
                3,
            ),
            "unit": spec["unit"],
        },
        "data": [],
    }


def _run_kmeans(frame: pd.DataFrame) -> dict[str, Any]:
    key = "kmeans"
    column = next(
        (
            name for name in (
                "duration_days",
                "case_duration_days",
                "actual_case_duration_months",
            )
            if name in frame
        ),
        None,
    )
    if column is None:
        return _blocked(key, "A duration_days or actual_case_duration_months column is required.")
    values = pd.to_numeric(frame[column], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    values = values[values > 0]
    if len(values) < 3:
        return _blocked(key, "At least 3 positive duration values are required.", len(values))
    transformed = np.log1p(values.to_numpy().reshape(-1, 1))
    scaled = StandardScaler().fit_transform(transformed)
    labels = KMeans(n_clusters=3, random_state=RANDOM_STATE, n_init=10).fit_predict(scaled)
    groups = pd.DataFrame({"duration": values.to_numpy(), "cluster": labels})
    summaries = (
        groups.groupby("cluster")["duration"]
        .agg(count="count", mean="mean", median="median", minimum="min", maximum="max")
        .sort_values("median")
    )
    data = [
        {
            "group": index + 1,
            "count": int(row["count"]),
            "mean": round(float(row["mean"]), 2),
            "median": round(float(row["median"]), 2),
            "minimum": round(float(row["minimum"]), 2),
            "maximum": round(float(row["maximum"]), 2),
        }
        for index, (_, row) in enumerate(summaries.iterrows())
    ]
    return {
        "key": key,
        "status": "ran",
        "records": len(values),
        "message": (
            f"Grouped positive durations in {column} into three exploratory groups. "
            "Groups do not describe case types, delay causes, or case outcomes."
        ),
        "metrics": {"groups": len(data), "duration_column": column},
        "data": data,
    }


def _run_time_series(frame: pd.DataFrame) -> dict[str, Any]:
    key = "time_series"
    if "filing_date" not in frame:
        return _blocked(key, "A filing_date column is required.")
    decision_column = next(
        (name for name in ("decision_date", "disposal_date") if name in frame),
        None,
    )
    if decision_column is None:
        return _blocked(key, "A decision_date or disposal_date column is required.")
    filings = pd.to_datetime(frame["filing_date"], errors="coerce").dropna()
    decisions = pd.to_datetime(frame[decision_column], errors="coerce").dropna()
    if filings.empty:
        return _blocked(key, "No valid filing dates were found.")
    monthly_filed = filings.dt.to_period("M").value_counts().sort_index()
    monthly_decided = decisions.dt.to_period("M").value_counts().sort_index()
    months = sorted(set(monthly_filed.index) | set(monthly_decided.index))
    data = [
        {
            "month": str(month),
            "filed": int(monthly_filed.get(month, 0)),
            "decided": int(monthly_decided.get(month, 0)),
        }
        for month in months
    ]
    peak = max(data, key=lambda item: item["filed"])
    return {
        "key": key,
        "status": "ran",
        "records": len(frame),
        "message": "Historical monthly counts only; this analysis does not forecast future filings or decisions.",
        "metrics": {
            "valid_filing_dates": int(len(filings)),
            "valid_decision_dates": int(len(decisions)),
            "months": len(data),
            "peak_filing_month": peak["month"],
            "peak_filings": peak["filed"],
        },
        "data": data[-24:],
    }


def _run_correlation(frame: pd.DataFrame) -> dict[str, Any]:
    key = "correlation"
    excluded = {"case_id", "lawyer_id", "id"}
    duration_aliases = {
        "actual_case_duration_months",
        "case_duration_days",
        "case_duration_months",
        "duration_days",
    }
    columns = [
        column for column in frame.columns
        if column not in excluded
        and column not in duration_aliases
        and not column.endswith("_id")
        and not column.startswith("female_")
    ]
    numeric = pd.DataFrame(
        {column: pd.to_numeric(frame[column], errors="coerce") for column in columns}
    )
    numeric = numeric.replace([np.inf, -np.inf], np.nan)
    numeric = numeric.loc[:, numeric.nunique(dropna=True) > 1]
    if "duration_days" in frame:
        duration = pd.to_numeric(frame["duration_days"], errors="coerce")
        if duration.nunique(dropna=True) > 1:
            numeric["duration_days"] = duration
    if len(numeric.columns) < 2:
        return _blocked(key, "At least two varying, non-identifier numeric columns are required.")
    correlation = numeric.corr(method="pearson")
    pairs = []
    names = list(correlation.columns)
    for index, left in enumerate(names):
        for right in names[index + 1:]:
            value = correlation.loc[left, right]
            if pd.notna(value):
                pairs.append({"first": left, "second": right, "value": round(float(value), 4)})
    pairs.sort(key=lambda item: abs(item["value"]), reverse=True)
    return {
        "key": key,
        "status": "ran",
        "records": len(frame),
        "message": "Pearson correlations show linear association only, not causation.",
        "metrics": {"numeric_columns": len(names), "pairs": len(pairs)},
        "data": pairs[:20],
    }


def run_court_analyses(dataframe: pd.DataFrame) -> list[dict[str, Any]]:
    frame = _limited_frame(dataframe)
    results = [
        _run_regression(frame, key, spec)
        for key, spec in REGRESSION_MODELS.items()
    ]
    results.extend(
        [
            _run_kmeans(frame),
            _run_time_series(frame),
            _run_correlation(frame),
        ]
    )
    return results
