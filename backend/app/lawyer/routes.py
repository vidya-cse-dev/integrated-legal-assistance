import csv
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

router = APIRouter(
    prefix="/lawyer",
    tags=["Lawyer"],
)


# ---------------- AI CASE ANALYSIS ----------------

class CaseAnalysisRequest(BaseModel):
    case_details: str = Field(
        ...,
        min_length=10,
        description="Details of the case submitted by the client",
    )


@router.post("/analyse-case")
def analyse_case_endpoint(request: CaseAnalysisRequest):
    """Generate a preliminary AI-assisted legal case analysis."""

    try:
        from app.lawyer.services.case_analysis import analyse_case

        result = analyse_case(request.case_details)
        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except (ImportError, ModuleNotFoundError) as exc:
        raise HTTPException(
            status_code=503,
            detail="AI case analysis dependencies are unavailable. Install the backend requirements and try again.",
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to analyse the case. Please try again later.",
        ) from exc


# ---------------- LAWYER RECOMMENDATIONS ----------------

DATASET_PATH = (
    Path(__file__).resolve().parents[3]
    / "datasets"
    / "sample_lawyers_100.csv"
)


@router.get("/recommend")
def recommend_lawyers(
    specialization: str = Query(..., min_length=2),
    city: str = Query(..., min_length=2),
):
    """Find lawyers matching the requested specialization and city."""

    if not DATASET_PATH.is_file():
        raise HTTPException(
            status_code=500,
            detail="Lawyer dataset not found.",
        )

    try:
        with open(
            DATASET_PATH,
            mode="r",
            encoding="utf-8-sig",
            newline="",
        ) as file:
            lawyers = list(csv.DictReader(file))

        matches = [
            lawyer
            for lawyer in lawyers
            if lawyer.get("specialization", "").strip().casefold()
            == specialization.strip().casefold()
            and lawyer.get("city", "").strip().casefold()
            == city.strip().casefold()
        ]

        return {
            "count": len(matches),
            "lawyers": matches,
        }

    except (OSError, csv.Error) as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to read the lawyer dataset.",
        ) from exc