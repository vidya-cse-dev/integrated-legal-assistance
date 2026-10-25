
import json
from collections import Counter
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Date, Integer, case as sql_case, cast, func
from sqlalchemy.orm import Session

from app.core.security import Principal, require_admin
from app.db.database import get_db
from app.models.court_access_request import CourtAccessRequest
from app.models.court_case import CourtCase
from app.models.dataset_upload import DatasetUpload

router = APIRouter(
    prefix="/admin/analytics",
    tags=["Admin Analytics"],
)


@router.get("/summary")
def get_analytics_summary(
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    total_requests = (
        db.query(func.count(CourtAccessRequest.id)).scalar() or 0
    )

    pending_requests = (
        db.query(func.count(CourtAccessRequest.id))
        .filter(CourtAccessRequest.status == "pending")
        .scalar()
        or 0
    )

    approved_requests = (
        db.query(func.count(CourtAccessRequest.id))
        .filter(CourtAccessRequest.status == "approved")
        .scalar()
        or 0
    )

    rejected_requests = (
        db.query(func.count(CourtAccessRequest.id))
        .filter(CourtAccessRequest.status == "rejected")
        .scalar()
        or 0
    )

    def percentage(count: int) -> float:
        if total_requests == 0:
            return 0.0

        return round((count / total_requests) * 100, 2)

    return {
        "total_requests": total_requests,
        "pending_requests": pending_requests,
        "approved_requests": approved_requests,
        "rejected_requests": rejected_requests,
        "status_percentages": {
            "pending": percentage(pending_requests),
            "approved": percentage(approved_requests),
            "rejected": percentage(rejected_requests),
        },
    }


@router.get("/daily")
def get_daily_analytics(
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    request_date = cast(CourtAccessRequest.created_at, Date)

    results = (
        db.query(
            request_date.label("date"),
            func.count(CourtAccessRequest.id).label("total_requests"),
        )
        .group_by(request_date)
        .order_by(request_date)
        .all()
    )

    return [
        {
            "date": str(row.date),
            "total_requests": row.total_requests,
        }
        for row in results
    ]


@router.get("/cases")
def get_case_analytics(
    start_date: date | None = None,
    end_date: date | None = None,
    case_type: str | None = None,
    court_name: str | None = None,
    db: Session = Depends(get_db),
    _admin: Principal = Depends(require_admin),
):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=400, detail="start_date must not be after end_date.")

    base_query = db.query(CourtCase)
    if case_type:
        base_query = base_query.filter(CourtCase.case_type == case_type)
    if court_name:
        base_query = base_query.filter(CourtCase.court_name == court_name)

    filed_query = base_query.filter(CourtCase.filing_date.isnot(None))
    if start_date:
        filed_query = filed_query.filter(CourtCase.filing_date >= start_date)
    if end_date:
        filed_query = filed_query.filter(CourtCase.filing_date <= end_date)

    month_expression = (
        func.strftime("%Y-%m", CourtCase.filing_date)
        if db.bind is not None and db.bind.dialect.name == "sqlite"
        else func.date_format(CourtCase.filing_date, "%Y-%m")
    )
    filed_rows = (
        filed_query.with_entities(
            month_expression.label("month"),
            func.count(CourtCase.id).label("count"),
        )
        .group_by("month")
        .order_by("month")
        .all()
    )

    disposed_query = base_query.filter(
        CourtCase.status == "disposed",
        CourtCase.decision_date.isnot(None),
    )
    if start_date:
        disposed_query = disposed_query.filter(CourtCase.decision_date >= start_date)
    if end_date:
        disposed_query = disposed_query.filter(CourtCase.decision_date <= end_date)
    disposed_month_expression = (
        func.strftime("%Y-%m", CourtCase.decision_date)
        if db.bind is not None and db.bind.dialect.name == "sqlite"
        else func.date_format(CourtCase.decision_date, "%Y-%m")
    )
    disposed_rows = (
        disposed_query.with_entities(
            disposed_month_expression.label("month"),
            func.count(CourtCase.id).label("count"),
        )
        .group_by("month")
        .order_by("month")
        .all()
    )

    filed_by_month = {row.month: int(row.count) for row in filed_rows}
    disposed_by_month = {row.month: int(row.count) for row in disposed_rows}
    months = sorted(set(filed_by_month) | set(disposed_by_month))

    distribution_query = base_query.filter(
        CourtCase.status == "disposed",
        CourtCase.decision_date.isnot(None),
    )
    if start_date:
        distribution_query = distribution_query.filter(
            CourtCase.decision_date >= start_date
        )
    if end_date:
        distribution_query = distribution_query.filter(
            CourtCase.decision_date <= end_date
        )
    if db.bind is not None and db.bind.dialect.name == "sqlite":
        duration_days = cast(
            func.julianday(CourtCase.decision_date)
            - func.julianday(CourtCase.filing_date),
            Integer,
        )
    else:
        duration_days = func.datediff(
            CourtCase.decision_date, CourtCase.filing_date
        )
    duration_group = sql_case(
        (duration_days <= 30, "0-30 days"),
        (duration_days <= 90, "31-90 days"),
        (duration_days <= 365, "91-365 days"),
        else_="Over 365 days",
    )
    duration_rows = (
        distribution_query.filter(
            CourtCase.filing_date.isnot(None),
            CourtCase.decision_date >= CourtCase.filing_date,
        )
        .with_entities(
            duration_group.label("duration_group"),
            func.count(CourtCase.id).label("count"),
        )
        .group_by("duration_group")
        .all()
    )
    duration_distribution = {
        "0-30 days": 0,
        "31-90 days": 0,
        "91-365 days": 0,
        "Over 365 days": 0,
    }
    for row in duration_rows:
        duration_distribution[row.duration_group] = int(row.count)
    duration_case_count = sum(duration_distribution.values())
    status_query = base_query
    if start_date:
        status_query = status_query.filter(CourtCase.filing_date >= start_date)
    if end_date:
        status_query = status_query.filter(CourtCase.filing_date <= end_date)
    status_rows = (
        status_query.with_entities(
            CourtCase.status,
            func.count(CourtCase.id).label("count"),
        )
        .group_by(CourtCase.status)
        .all()
    )
    total_cases = int(status_query.with_entities(func.count(CourtCase.id)).scalar() or 0)
    type_rows = (
        status_query.with_entities(
            CourtCase.case_type,
            func.count(CourtCase.id).label("count"),
        )
        .group_by(CourtCase.case_type)
        .order_by(func.count(CourtCase.id).desc(), CourtCase.case_type)
        .all()
    )
    court_rows = (
        status_query.with_entities(
            CourtCase.court_name,
            func.count(CourtCase.id).label("count"),
        )
        .group_by(CourtCase.court_name)
        .order_by(func.count(CourtCase.id).desc(), CourtCase.court_name)
        .all()
    )
    dataset_status_rows = (
        db.query(
            DatasetUpload.validation_status,
            DatasetUpload.approval_status,
            func.count(DatasetUpload.id).label("count"),
        )
        .group_by(DatasetUpload.validation_status, DatasetUpload.approval_status)
        .all()
    )
    dataset_counts = {
        "total": 0,
        "valid": 0,
        "invalid": 0,
        "pending": 0,
        "approved": 0,
        "rejected": 0,
    }
    for row in dataset_status_rows:
        count = int(row.count)
        dataset_counts["total"] += count
        if row.validation_status in {"valid", "invalid"}:
            dataset_counts[row.validation_status] += count
        if row.approval_status in {"pending", "approved", "rejected"}:
            dataset_counts[row.approval_status] += count
    validation_error_counts: Counter[str] = Counter()
    for (stored_report,) in (
        db.query(DatasetUpload.validation_report)
        .filter(DatasetUpload.validation_report.isnot(None))
        .all()
    ):
        try:
            report = json.loads(stored_report or "{}")
        except json.JSONDecodeError:
            continue
        if not isinstance(report, dict):
            continue
        for row_error in report.get("row_errors", []):
            if not isinstance(row_error, dict):
                continue
            for message in row_error.get("errors", []):
                if isinstance(message, str):
                    validation_error_counts[message] += 1
        for warning in report.get("warnings", []):
            if isinstance(warning, str):
                validation_error_counts[f"Warning: {warning}"] += 1
    return {
        "source": "live_court_cases",
        "date_range_definition": (
            "Case totals, status, type, and court distributions use filing_date; "
            "monthly filed uses filing_date and monthly disposed uses decision_date. "
            "Duration buckets use disposed cases with nonnegative filing-to-decision "
            "dates and apply date filters to decision_date."
        ),
        "filters": {
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
            "case_type": case_type,
            "court_name": court_name,
        },
        "monthly": [
            {
                "month": month,
                "filed": filed_by_month.get(month, 0),
                "disposed": disposed_by_month.get(month, 0),
            }
            for month in months
        ],
        "duration_distribution": duration_distribution,
        "duration_case_count": duration_case_count,
        "status_distribution": {
            row.status: int(row.count) for row in status_rows
        },
        "total_cases": total_cases,
        "pending_cases": int(
            status_query.filter(CourtCase.status == "pending")
            .with_entities(func.count(CourtCase.id))
            .scalar()
            or 0
        ),
        "disposed_cases": int(
            status_query.filter(CourtCase.status == "disposed")
            .with_entities(func.count(CourtCase.id))
            .scalar()
            or 0
        ),
        "by_case_type": [
            {"label": row.case_type, "count": int(row.count)}
            for row in type_rows
        ],
        "by_court": [
            {"label": row.court_name, "count": int(row.count)}
            for row in court_rows
        ],
        "datasets": dataset_counts,
        "validation_error_summary": [
            {"message": message, "count": count}
            for message, count in validation_error_counts.most_common(10)
        ],
    }
