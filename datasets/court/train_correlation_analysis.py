
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "cleaned" / "justice_2018_training_candidate.csv"
OUTPUT_DIR = BASE_DIR / "correlation_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MATRIX_FILE = OUTPUT_DIR / "correlation_matrix.csv"
REPORT_FILE = OUTPUT_DIR / "correlation_report.json"
CHART_FILE = OUTPUT_DIR / "correlation_heatmap.png"

# Only use features whose meaning we can interpret.
BASE_COLUMNS = [
    "duration_days",
    "female_defendant",
    "female_petitioner",
    "female_adv_def",
    "female_adv_pet",
]


def encode_gender(series):
    """Encode 0=male and 1=female; exclude unclear/missing codes."""
    values = series.astype("string").str.strip().str.lower()

    # Handle strings such as "0 male" and "1 female".
    result = pd.Series(float("nan"), index=series.index, dtype="float64")
    result.loc[values.str.match(r"^0\b", na=False)] = 0
    result.loc[values.str.match(r"^1\b", na=False)] = 1

    # Also support columns stored directly as numeric 0/1.
    numeric = pd.to_numeric(series, errors="coerce")
    result.loc[numeric.isin([0, 1])] = numeric.loc[numeric.isin([0, 1])]

    return result


def clean_binary(series):
    """Keep 0/1 values; treat special codes as missing."""
    numeric = pd.to_numeric(series, errors="coerce")
    return numeric.where(numeric.isin([0, 1]))


def main():
    if not DATA_FILE.exists():
        raise FileNotFoundError(f"Dataset not found: {DATA_FILE}")

    print("Loading historical court dataset...")
    df = pd.read_csv(DATA_FILE, usecols=BASE_COLUMNS, low_memory=False)

    data = pd.DataFrame(index=df.index)
    data["duration_days"] = pd.to_numeric(
        df["duration_days"], errors="coerce"
    )

    data["female_defendant"] = encode_gender(df["female_defendant"])
    data["female_petitioner"] = encode_gender(df["female_petitioner"])
    data["female_adv_def"] = clean_binary(df["female_adv_def"])
    data["female_adv_pet"] = clean_binary(df["female_adv_pet"])

    # Invalid/non-positive durations cannot be interpreted as case duration.
    data.loc[data["duration_days"] <= 0, "duration_days"] = float("nan")

    # Remove features with no variation.
    data = data.loc[:, data.nunique(dropna=True) > 1]

    if "duration_days" not in data.columns:
        raise ValueError("duration_days has no usable variation.")

    if len(data.columns) < 2:
        raise ValueError("Not enough varying numeric features for correlation.")

    # Pairwise Pearson correlation; pandas excludes missing pairs.
    correlation = data.corr(method="pearson")
    correlation.to_csv(MATRIX_FILE)

    target_correlations = (
        correlation["duration_days"]
        .drop("duration_days", errors="ignore")
        .dropna()
        .sort_values(key=lambda values: values.abs(), ascending=False)
    )

    report = {
        "dataset": str(DATA_FILE),
        "records_loaded": int(len(df)),
        "duration_valid_records": int(data["duration_days"].notna().sum()),
        "numeric_columns_analyzed": list(data.columns),
        "method": "Pearson correlation",
        "missing_values_by_feature": {
            column: int(data[column].isna().sum())
            for column in data.columns
        },
        "duration_correlations": {
            column: round(float(value), 4)
            for column, value in target_correlations.items()
        },
        "interpretation_note": (
            "Correlation measures linear association, not causation. "
            "Gender fields use 0=male and 1=female; unclear and missing "
            "codes are excluded. Special numeric codes are not treated "
            "as measured values. Results depend on the candidate dataset "
            "and may not represent all filed or pending cases."
        ),
    }

    REPORT_FILE.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    fig, ax = plt.subplots(
        figsize=(max(8, len(correlation.columns) * 1.2),
                 max(6, len(correlation.columns) * 0.9))
    )

    image = ax.imshow(
        correlation.to_numpy(),
        vmin=-1,
        vmax=1,
        aspect="auto",
        cmap="coolwarm",
    )

    ax.set_xticks(range(len(correlation.columns)))
    ax.set_yticks(range(len(correlation.index)))
    ax.set_xticklabels(correlation.columns, rotation=45, ha="right")
    ax.set_yticklabels(correlation.index)
    ax.set_title("Historical Case Duration: Correlation Matrix")

    for i in range(len(correlation.index)):
        for j in range(len(correlation.columns)):
            value = correlation.iloc[i, j]
            if pd.notna(value):
                ax.text(j, i, f"{value:.2f}",
                        ha="center", va="center", fontsize=8)

    fig.colorbar(image, ax=ax, label="Pearson correlation")
    fig.tight_layout()
    fig.savefig(CHART_FILE, dpi=150)
    plt.close(fig)

    print("\n=== CORRELATION ANALYSIS COMPLETE ===")
    print(f"Records loaded: {len(df):,}")
    print(f"Valid durations: {data['duration_days'].notna().sum():,}")
    print("\nCorrelations with duration_days:")
    print(target_correlations.round(4).to_string())
    print("\nSaved outputs:")
    print(MATRIX_FILE)
    print(REPORT_FILE)
    print(CHART_FILE)


if __name__ == "__main__":
    main()
