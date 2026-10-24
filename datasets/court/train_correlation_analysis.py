
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = (
    BASE_DIR / "cleaned" / "justice_2018_training_candidate.csv"
)
OUTPUT_DIR = BASE_DIR / "correlation_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MATRIX_FILE = OUTPUT_DIR / "correlation_matrix.csv"
REPORT_FILE = OUTPUT_DIR / "correlation_report.json"
CHART_FILE = OUTPUT_DIR / "correlation_heatmap.png"

NUMERIC_COLUMNS = [
    "duration_days",
    "year",
    "state_code",
    "dist_code",
    "court_no",
    "judge_position",
    "female_defendant",
    "female_petitioner",
    "female_adv_def",
    "female_adv_pet",
]


def main():
    if not DATA_FILE.exists():
        raise FileNotFoundError(f"Dataset not found: {DATA_FILE}")

    print("Loading data for correlation analysis...")

    df = pd.read_csv(DATA_FILE)

    available = [c for c in NUMERIC_COLUMNS if c in df.columns]
    if "duration_days" not in available:
        raise ValueError("duration_days target is missing from the dataset.")

    data = df[available].copy()

    for col in available:
        data[col] = pd.to_numeric(data[col], errors="coerce")

    # Remove columns with no variation; correlation is undefined for them.
    data = data.loc[:, data.nunique(dropna=True) > 1]

    # Numeric codes such as state_code and court_no are identifiers, not
    # quantities. Exclude them from the primary correlation matrix.
    identifier_columns = [
        c for c in ["year", "state_code", "dist_code", "court_no",
                    "judge_position"]
        if c in data.columns
    ]

    analysis_columns = [
        c for c in data.columns if c not in identifier_columns
    ]

    numeric_data = data[analysis_columns]
    correlation = numeric_data.corr(method="pearson")

    correlation.to_csv(MATRIX_FILE)

    target_correlations = (
        correlation["duration_days"]
        .drop("duration_days", errors="ignore")
        .dropna()
        .sort_values(key=lambda x: x.abs(), ascending=False)
    )

    report = {
        "dataset": str(DATA_FILE),
        "records_loaded": int(len(df)),
        "numeric_columns_analyzed": list(numeric_data.columns),
        "method": "Pearson correlation",
        "duration_correlations": {
            key: round(float(value), 4)
            for key, value in target_correlations.items()
        },
        "interpretation_note": (
            "Correlation indicates linear association, not causation. "
            "Binary indicators may be imbalanced. Numeric identifiers "
            "were excluded from the primary correlation matrix."
        ),
    }

    REPORT_FILE.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    # Draw a correlation heatmap using Matplotlib only.
    fig, ax = plt.subplots(
        figsize=(max(8, len(correlation.columns) * 1.1),
                 max(6, len(correlation.columns) * 0.8))
    )

    image = ax.imshow(
        correlation.to_numpy(),
        vmin=-1,
        vmax=1,
        aspect="auto",
    )

    ax.set_xticks(range(len(correlation.columns)))
    ax.set_yticks(range(len(correlation.index)))
    ax.set_xticklabels(
        correlation.columns, rotation=45, ha="right"
    )
    ax.set_yticklabels(correlation.index)
    ax.set_title("Historical Case Duration: Correlation Matrix")

    for i in range(len(correlation.index)):
        for j in range(len(correlation.columns)):
            value = correlation.iloc[i, j]
            if pd.notna(value):
                ax.text(
                    j, i, f"{value:.2f}",
                    ha="center", va="center", fontsize=8,
                )

    fig.colorbar(image, ax=ax, label="Pearson correlation")
    fig.tight_layout()
    fig.savefig(CHART_FILE, dpi=150)
    plt.close(fig)

    print("\n=== CORRELATION ANALYSIS COMPLETE ===")
    print(f"Records loaded: {len(df):,}")
    print("\nCorrelations with duration_days:")
    print(target_correlations.round(4).to_string())
    print("\nSaved outputs:")
    print(MATRIX_FILE)
    print(REPORT_FILE)
    print(CHART_FILE)


if __name__ == "__main__":
    main()
