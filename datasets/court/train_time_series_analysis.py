
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

# --------------------------------------------------
# Configuration
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = (
    BASE_DIR
    / "cleaned"
    / "justice_2018_training_candidate.csv"
)

OUTPUT_DIR = BASE_DIR / "time_series_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MONTHLY_CSV = OUTPUT_DIR / "monthly_court_trends.csv"
REPORT_JSON = OUTPUT_DIR / "time_series_report.json"
FILINGS_CHART = OUTPUT_DIR / "monthly_filings.png"
DECISIONS_CHART = OUTPUT_DIR / "monthly_decisions.png"

# --------------------------------------------------
# Load data
# --------------------------------------------------

def main():
    if not DATA_FILE.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATA_FILE}"
        )

    print("Loading historical court dataset...")

    df = pd.read_csv(
        DATA_FILE,
        usecols=["date_of_filing", "date_of_decision"],
    )

    df["date_of_filing"] = pd.to_datetime(
        df["date_of_filing"], errors="coerce"
    )
    df["date_of_decision"] = pd.to_datetime(
        df["date_of_decision"], errors="coerce"
    )

    valid_filings = df["date_of_filing"].dropna()
    valid_decisions = df["date_of_decision"].dropna()

    if valid_filings.empty:
        raise ValueError("No valid filing dates were found.")

    # --------------------------------------------------
    # Monthly filing and decision trends
    # --------------------------------------------------

    filing_counts = (
        valid_filings.dt.to_period("M")
        .value_counts()
        .sort_index()
        .rename("filings")
    )

    decision_counts = (
        valid_decisions.dt.to_period("M")
        .value_counts()
        .sort_index()
        .rename("decisions")
    )

    all_months = pd.period_range(
        start=min(filing_counts.index.min(),
                  decision_counts.index.min())
        if not decision_counts.empty
        else filing_counts.index.min(),
        end=max(filing_counts.index.max(),
                decision_counts.index.max())
        if not decision_counts.empty
        else filing_counts.index.max(),
        freq="M",
    )

    monthly = pd.DataFrame(index=all_months)
    monthly.index.name = "month"

    monthly = monthly.join(filing_counts, how="left")
    monthly = monthly.join(decision_counts, how="left")

    monthly[["filings", "decisions"]] = (
        monthly[["filings", "decisions"]]
        .fillna(0)
        .astype(int)
    )

    monthly["filings_3_month_avg"] = (
        monthly["filings"]
        .rolling(window=3, min_periods=1)
        .mean()
        .round(2)
    )

    monthly["decisions_3_month_avg"] = (
        monthly["decisions"]
        .rolling(window=3, min_periods=1)
        .mean()
        .round(2)
    )

    monthly["filings_change_pct"] = (
        monthly["filings"]
        .pct_change(fill_method=None)
        .mul(100)
        .replace([float("inf"), -float("inf")], float("nan"))
        .round(2)
    )

    monthly["decisions_change_pct"] = (
        monthly["decisions"]
        .pct_change(fill_method=None)
        .mul(100)
        .replace([float("inf"), -float("inf")], float("nan"))
        .round(2)
    )

    monthly_output = monthly.copy()
    monthly_output.index = monthly_output.index.astype(str)
    monthly_output.to_csv(MONTHLY_CSV)

    # --------------------------------------------------
    # Summary statistics
    # --------------------------------------------------

    report = {
        "dataset": str(DATA_FILE),
        "scope": (
            "Cases filed in 2018; recorded decisions may occur "
            "in later years. Decision dates may be missing."
        ),
        "records_loaded": int(len(df)),
        "valid_filing_dates": int(valid_filings.size),
        "missing_filing_dates": int(df["date_of_filing"].isna().sum()),
        "valid_decision_dates": int(valid_decisions.size),
        "missing_decision_dates": int(df["date_of_decision"].isna().sum()),
        "months_analyzed": int(len(monthly)),
        "total_filings_by_filing_date": int(monthly["filings"].sum()),
        "total_decisions_by_decision_date": int(monthly["decisions"].sum()),
        "peak_filing_month": str(monthly["filings"].idxmax()),
        "peak_filing_count": int(monthly["filings"].max()),
        "peak_decision_month": (
            str(monthly["decisions"].idxmax())
            if monthly["decisions"].sum() > 0
            else None
        ),
        "peak_decision_count": int(monthly["decisions"].max()),
        "interpretation_warning": (
            "These are counts by filing and decision date, not a complete "
            "measure of monthly pending cases. This dataset contains "
            "2018 filing cohorts and may not represent all court activity."
        ),
    }

    REPORT_JSON.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    # --------------------------------------------------
    # Generate charts
    # --------------------------------------------------

    plot_data = monthly.copy()
    plot_data.index = plot_data.index.to_timestamp()

    plt.figure(figsize=(12, 5))
    plt.plot(
        plot_data.index,
        plot_data["filings"],
        label="Monthly filings",
    )
    plt.plot(
        plot_data.index,
        plot_data["filings_3_month_avg"],
        label="3-month average",
    )
    plt.title("Historical Court Filing Trend")
    plt.xlabel("Month")
    plt.ylabel("Number of cases")
    plt.legend()
    plt.tight_layout()
    plt.savefig(FILINGS_CHART, dpi=150)
    plt.close()

    plt.figure(figsize=(12, 5))
    plt.plot(
        plot_data.index,
        plot_data["decisions"],
        label="Monthly decisions",
    )
    plt.plot(
        plot_data.index,
        plot_data["decisions_3_month_avg"],
        label="3-month average",
    )
    plt.title("Historical Court Decision Trend")
    plt.xlabel("Month")
    plt.ylabel("Number of decisions")
    plt.legend()
    plt.tight_layout()
    plt.savefig(DECISIONS_CHART, dpi=150)
    plt.close()

    print("\n=== TIME-SERIES ANALYSIS COMPLETE ===")
    print(f"Records loaded: {report['records_loaded']:,}")
    print(f"Valid filing dates: {report['valid_filing_dates']:,}")
    print(f"Valid decision dates: {report['valid_decision_dates']:,}")
    print(f"Months analyzed: {report['months_analyzed']}")
    print(f"Peak filing month: {report['peak_filing_month']}")
    print(f"Peak filing count: {report['peak_filing_count']:,}")
    print(f"Peak decision month: {report['peak_decision_month']}")
    print(f"Peak decision count: {report['peak_decision_count']:,}")

    print("\nSaved outputs:")
    print(MONTHLY_CSV)
    print(REPORT_JSON)
    print(FILINGS_CHART)
    print(DECISIONS_CHART)


if __name__ == "__main__":
    main()
