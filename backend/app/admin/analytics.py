
import json
from collections import Counter
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Date, Integer, case as sql_case, cast, func, inspect, text
from sqlalchemy.orm import Session

from app.core.security import Principal, require_admin
from app.db.database import get_db
from app.lawyer.profile_routes import (
    HISTORICAL_CASE_CATEGORY_BY_SPECIALIZATION,
    get_historical_case_examples_for_specialization,
)
from app.models.court_access_request import CourtAccessRequest
from app.models.court_case import CourtCase
from app.models.dataset_upload import DatasetUpload

router = APIRouter(
    prefix="/admin/analytics",
    tags=["Admin Analytics"],
)


def _lawyer_caseload_analytics(
    db: Session,
    start_date: date | None,
    end_date: date | None,
    case_type: str | None,
    court_name: str | None,
) -> dict:
    def parse_date(value: object) -> date | None:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        parsed = date.fromisoformat(str(value)[:10])
        return parsed

    inspector = inspect(db.get_bind())
    if not inspector.has_table("lawyers"):
        return {
            "lawyer_count": 0,
            "lawyers_with_cases": 0,
            "total_cases": 0,
            "consultation_count": 0,
            "source": "explicitly_lawyer_linked_records",
            "lawyers": [],
        }

    profile_columns = {
        column["name"] for column in inspector.get_columns("lawyers")
    }
    source_id_select = (
        "l.source_lawyer_id" if "source_lawyer_id" in profile_columns else "NULL"
    )
    specialization_select = (
        "l.specialization" if "specialization" in profile_columns else "NULL"
    )
    active_filter = "AND l.is_active = 1" if "is_active" in profile_columns else ""
    lawyers = db.execute(
        text(f"""
            SELECT l.id AS lawyer_id, l.name AS lawyer_name,
                   {source_id_select} AS source_lawyer_id,
                   {specialization_select} AS specialization,
                   u.id AS auth_user_id, u.email
            FROM lawyers AS l
            JOIN auth_users AS u ON u.id = l.auth_user_id
            WHERE u.role = 'lawyer' AND u.is_active = 1 {active_filter}
            ORDER BY l.name, l.id
        """)
    ).mappings().all()
    caseloads = {
        int(lawyer["auth_user_id"]): {
            "lawyer_id": int(lawyer["lawyer_id"]),
            "source_lawyer_id": lawyer["source_lawyer_id"],
            "lawyer_name": lawyer["lawyer_name"],
            "specialization": lawyer["specialization"],
            "email": lawyer["email"],
            "court_linked_cases": 0,
            "pending_cases": 0,
            "in_progress_cases": 0,
            "closed_cases": 0,
            "other_case_statuses": 0,
            "accepted_consultations": 0,
            "completed_consultations": 0,
            "historical_sample_category": None,
            "historical_sample_count": 0,
            "historical_sample_pending_count": 0,
        }
        for lawyer in lawyers
    }

    specialization_samples: dict[str, dict] = {}
    category_lawyer_ids: dict[str, list[int]] = {}
    category_lawyer_names: dict[str, list[str]] = {}
    for caseload in caseloads.values():
        specialization = str(caseload["specialization"] or "").strip()
        category = HISTORICAL_CASE_CATEGORY_BY_SPECIALIZATION.get(
            specialization.casefold()
        )
        if category is None:
            continue
        caseload["historical_sample_category"] = category
        category_lawyer_ids.setdefault(category, []).append(caseload["lawyer_id"])
        category_lawyer_names.setdefault(category, []).append(
            f"{caseload['lawyer_name']} · "
            f"{caseload['source_lawyer_id'] or caseload['lawyer_id']}"
        )
        if category not in specialization_samples:
            specialization_samples[category] = (
                get_historical_case_examples_for_specialization(specialization)
            )
        caseload["historical_sample_count"] = specialization_samples[category][
            "count"
        ]
        caseload["historical_sample_pending_count"] = sum(
            str(sample["status"] or "").strip().casefold() == "pending"
            for sample in specialization_samples[category]["cases"]
        )

    historical_sample_cases = []
    for category, samples in specialization_samples.items():
        for sample in samples["cases"]:
            historical_sample_cases.append({
                **sample,
                "matched_category": category,
                "matched_lawyer_ids": category_lawyer_ids[category],
                "matched_lawyer_names": category_lawyer_names[category],
            })
    historical_sample_cases.sort(
        key=lambda item: (
            item.get("filing_date") or "",
            item["case_number"].casefold(),
        ),
        reverse=True,
    )

    if inspector.has_table("uploaded_case_statuses") and inspector.has_table(
        "dataset_uploads"
    ):
        case_rows = db.execute(
            text("""
                SELECT s.id, s.lawyer_user_id, s.case_number, s.title,
                       s.case_type, s.court_name, s.filing_date, s.status,
                       s.decision_date, s.updated_at, d.filename
                FROM uploaded_case_statuses AS s
                JOIN dataset_uploads AS d ON d.id = s.dataset_id
                JOIN auth_users AS u ON u.id = s.lawyer_user_id
                WHERE s.lawyer_user_id IS NOT NULL
                  AND d.validation_status = 'valid'
                  AND d.approval_status = 'approved'
                  AND u.role = 'lawyer'
                  AND u.is_active = 1
                ORDER BY s.updated_at DESC, s.id DESC
            """)
        ).mappings().all()
        seen_cases: set[tuple[int, str]] = set()
        for row in case_rows:
            user_id = int(row["lawyer_user_id"])
            caseload = caseloads.get(user_id)
            if caseload is None:
                continue
            case_key = (user_id, str(row["case_number"]).strip().casefold())
            if case_key in seen_cases:
                continue
            seen_cases.add(case_key)
            filing_date = parse_date(row["filing_date"])
            decision_date = parse_date(row["decision_date"])
            if start_date and (filing_date is None or filing_date < start_date):
                continue
            if end_date and (filing_date is None or filing_date > end_date):
                continue
            if case_type and str(row["case_type"] or "").casefold() != case_type.casefold():
                continue
            if court_name and str(row["court_name"] or "").casefold() != court_name.casefold():
                continue

            normalized_status = str(row["status"] or "").strip().casefold()
            normalized_status = {
                "ongoing": "in_progress",
                "disposed": "closed",
                "completed": "closed",
            }.get(normalized_status, normalized_status)
            caseload["court_linked_cases"] += 1
            status_field = {
                "pending": "pending_cases",
                "in_progress": "in_progress_cases",
                "closed": "closed_cases",
            }.get(normalized_status)
            if status_field:
                caseload[status_field] += 1
            else:
                caseload["other_case_statuses"] += 1
            case_record = {
                "lawyer_id": caseload["lawyer_id"],
                "lawyer_name": caseload["lawyer_name"],
                "lawyer_email": caseload["email"],
                "source_lawyer_id": caseload["source_lawyer_id"],
                "case_number": row["case_number"],
                "title": row["title"],
                "case_type": row["case_type"],
                "court_name": row["court_name"],
                "filing_date": filing_date.isoformat() if filing_date else None,
                "status": normalized_status,
                "decision_date": decision_date.isoformat() if decision_date else None,
                "dataset_filename": row["filename"],
            }
            caseload.setdefault("cases", []).append(case_record)

    if inspector.has_table("consultation_requests"):
        conditions = [
            "cr.status IN ('Accepted', 'Completed')",
        ]
        parameters = {}
        if start_date:
            conditions.append("DATE(cr.requested_date) >= :start_date")
            parameters["start_date"] = start_date
        if end_date:
            conditions.append("DATE(cr.requested_date) <= :end_date")
            parameters["end_date"] = end_date
        consultation_rows = db.execute(
            text(f"""
                SELECT cr.lawyer_id, cr.status
                FROM consultation_requests AS cr
                WHERE {" AND ".join(conditions)}
            """),
            parameters,
        ).mappings().all()
        profiles_by_id = {
            int(caseload["lawyer_id"]): caseload
            for caseload in caseloads.values()
        }
        for row in consultation_rows:
            caseload = profiles_by_id.get(int(row["lawyer_id"] or 0))
            if caseload is None:
                continue
            if row["status"] == "Accepted":
                caseload["accepted_consultations"] += 1
            elif row["status"] == "Completed":
                caseload["completed_consultations"] += 1

    results = list(caseloads.values())
    for caseload in results:
        caseload_cases = caseload.pop("cases", [])
        caseload["total_matters"] = (
            caseload["court_linked_cases"]
            + caseload["accepted_consultations"]
            + caseload["completed_consultations"]
        )
        caseload_cases.sort(
            key=lambda item: (
                item["filing_date"] or "",
                item["case_number"].casefold(),
            ),
            reverse=True,
        )
        caseload["cases"] = caseload_cases
    results.sort(
        key=lambda item: (-item["total_matters"], item["lawyer_name"].casefold())
    )
    all_cases = sorted(
        (case_record for lawyer in results for case_record in lawyer["cases"]),
        key=lambda item: (
            item["filing_date"] or "",
            item["case_number"].casefold(),
        ),
        reverse=True,
    )
    status_distribution = Counter(
        case_record["status"] for case_record in all_cases
    )
    case_type_counts = Counter(
        case_record["case_type"] or "Unknown" for case_record in all_cases
    )
    court_counts = Counter(
        case_record["court_name"] or "Unknown" for case_record in all_cases
    )
    filed_by_month: Counter[str] = Counter()
    disposed_by_month: Counter[str] = Counter()
    duration_distribution = Counter(
        {
            "0-30 days": 0,
            "31-90 days": 0,
            "91-365 days": 0,
            "Over 365 days": 0,
        }
    )
    duration_case_count = 0
    for case_record in all_cases:
        filing_value = case_record["filing_date"]
        decision_value = case_record["decision_date"]
        if filing_value:
            filed_by_month[filing_value[:7]] += 1
        if decision_value and case_record["status"] == "closed":
            decision_date = date.fromisoformat(decision_value)
            if (
                (start_date is None or decision_date >= start_date)
                and (end_date is None or decision_date <= end_date)
            ):
                disposed_by_month[decision_value[:7]] += 1
                if filing_value:
                    filing_date = date.fromisoformat(filing_value)
                    duration_days = (decision_date - filing_date).days
                    if duration_days >= 0:
                        duration_case_count += 1
                        duration_group = (
                            "0-30 days" if duration_days <= 30 else
                            "31-90 days" if duration_days <= 90 else
                            "91-365 days" if duration_days <= 365 else
                            "Over 365 days"
                        )
                        duration_distribution[duration_group] += 1

    months = sorted(set(filed_by_month) | set(disposed_by_month))
    return {
        "lawyer_count": len(results),
        "lawyers_with_cases": sum(
            caseload["court_linked_cases"] > 0 for caseload in results
        ),
        "total_cases": sum(
            caseload["court_linked_cases"] for caseload in results
        ),
        "pending_cases": sum(
            caseload["pending_cases"] for caseload in results
        ),
        "in_progress_cases": sum(
            caseload["in_progress_cases"] for caseload in results
        ),
        "closed_cases": sum(
            caseload["closed_cases"] for caseload in results
        ),
        "consultation_count": sum(
            caseload["accepted_consultations"]
            + caseload["completed_consultations"]
            for caseload in results
        ),
        "source": "explicitly_lawyer_linked_records",
        "historical_sample_source": "specialization_matched_shared_examples",
        "historical_sample_case_count": len(historical_sample_cases),
        "historical_sample_notice": (
            "These shared historical examples are matched by specialization only. "
            "They are not verified as cases handled by any lawyer and are excluded "
            "from lawyer-linked case totals and analytics. The date, case type, "
            "and court filters do not apply to these examples."
        ),
        "historical_sample_cases": historical_sample_cases,
        "status_distribution": dict(status_distribution),
        "monthly": [
            {
                "month": month,
                "filed": filed_by_month[month],
                "disposed": disposed_by_month[month],
            }
            for month in months
        ],
        "by_case_type": [
            {"label": label, "count": count}
            for label, count in case_type_counts.most_common()
        ],
        "by_court": [
            {"label": label, "count": count}
            for label, count in court_counts.most_common()
        ],
        "duration_distribution": dict(duration_distribution),
        "duration_case_count": duration_case_count,
        "cases": all_cases,
        "note": (
            "Court cases include only deduplicated records linked to an active "
            "lawyer account in an approved, valid dataset. Consultation counts "
            "include accepted or completed requests. Shared historical samples "
            "are excluded because they are not verified as handled by a lawyer. "
            "Date filters use filing dates for court cases and requested dates "
            "for consultations; case-type and court filters apply only to court cases."
        ),
        "lawyers": results,
    }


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
        "lawyer_caseloads": _lawyer_caseload_analytics(
            db, start_date, end_date, case_type, court_name
        ),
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
