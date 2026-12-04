"""Contract-aligned intelligence endpoints (docs/api-contract.md sections 6-10)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.communication import draft_parent_message, triage_parent_query
from app.ai.db_helpers import (
    build_substitution_candidates,
    load_clash_inputs,
    load_student,
    normalize_translation_review_status,
    slot_to_ai_dict,
)
from app.ai.mock_channel import MockSendChannel
from app.ai.provider import get_provider
from app.ai.scoring import (
    detect_resource_clashes,
    rank_daily_digest,
    rank_substitution_candidates,
)
from app.ai.service import build_resource_clash_suggestion, build_substitution_suggestion
from app.core.errors import ApiError
from app.core.roles import Role, SuggestionStatus, SuggestionType
from app.core.security import require_roles
from app.db.session import get_db
from app.models.approval import MessageDraft, Suggestion
from app.models.audit import AuditEvent
from app.models.school import Staff
from app.models.timetable import TimetableSlot
from app.models.user import User
from app.schemas.approval import SuggestionDetail, SuggestionList, SuggestionSummary
from app.schemas.audit import AuditEventRead
from app.services import approvals as approval_service
from app.services import audit
from app.services.pagination import paginate

router = APIRouter(tags=["intelligence"])
_mock_channel = MockSendChannel()

CLINICAL_READ_ROLES = (Role.ADMIN.value, Role.COORDINATOR.value, Role.COUNSELOR.value)
OPS_ROLES = (Role.ADMIN.value, Role.COORDINATOR.value)
ALL_STAFF_ROLES = (
    Role.ADMIN.value,
    Role.COORDINATOR.value,
    Role.COUNSELOR.value,
    Role.TEACHER.value,
)
WEEKDAY_NAMES = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)
DEMO_ANCHOR_DATE = date(2026, 12, 4)


class SubstitutionSuggestBody(BaseModel):
    """Optional payload overriding which staff member is absent for a slot."""

    absent_staff_id: str | None = None


class ParentDraftCreateRequest(BaseModel):
    """Contract request for POST /api/v1/parents/drafts."""

    student_id: str
    language: str = "en"
    intent: str = "general_update"
    context: dict[str, Any] = Field(default_factory=dict)
    linked_suggestion_id: str | None = None
    use_provider: bool = False


class ParentQueryCreateRequest(BaseModel):
    """Contract request for POST /api/v1/parents/queries."""

    text: str = Field(min_length=1, max_length=4000)
    language: str = "en"
    channel: str = "app"
    student_id: str | None = None


def _suggestion_detail(db: Session, suggestion: Suggestion) -> SuggestionDetail:
    events = list(
        db.scalars(
            select(AuditEvent)
            .where(
                AuditEvent.entity_type == "suggestion",
                AuditEvent.entity_id == suggestion.id,
            )
            .order_by(AuditEvent.created_at.asc())
        )
    )
    detail = SuggestionDetail.model_validate(suggestion)
    return detail.model_copy(
        update={"audit_events": [AuditEventRead.model_validate(event) for event in events]}
    )


def _next_school_weekday(target_date: date) -> str:
    cursor = target_date + timedelta(days=1)
    while cursor.weekday() >= 5:
        cursor += timedelta(days=1)
    return WEEKDAY_NAMES[cursor.weekday()]


# ---------------------------------------------------------------------------
# Section 6: Attendance warnings
# ---------------------------------------------------------------------------


@router.get("/attendance/warnings", response_model=SuggestionList)
def list_attendance_warnings(
    user: Annotated[User, Depends(require_roles(*CLINICAL_READ_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    status_filter: Annotated[SuggestionStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> SuggestionList:
    """List attendance warning suggestions with their approval status."""
    statement = select(Suggestion).where(
        Suggestion.type == SuggestionType.ATTENDANCE_WARNING.value
    )
    if status_filter:
        statement = statement.where(Suggestion.status == status_filter.value)
    statement = statement.order_by(Suggestion.created_at.desc())
    items, total = paginate(db, statement, page, page_size)
    return SuggestionList(
        items=[SuggestionSummary.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/attendance/warnings/{warning_id}", response_model=SuggestionDetail)
def get_attendance_warning(
    warning_id: str,
    user: Annotated[User, Depends(require_roles(*CLINICAL_READ_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> SuggestionDetail:
    """Retrieve a single attendance warning suggestion with evidence and audit history."""
    suggestion = approval_service.get_suggestion(db, warning_id)
    if suggestion.type != SuggestionType.ATTENDANCE_WARNING.value:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "Attendance warning not found.")
    return _suggestion_detail(db, suggestion)


# ---------------------------------------------------------------------------
# Section 7: Substitutions
# ---------------------------------------------------------------------------


@router.get("/substitutions/{slot_id}/candidates")
def get_substitution_candidates(
    slot_id: str,
    user: Annotated[User, Depends(require_roles(*OPS_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    absent_staff_id: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    """Return deterministically ranked substitution candidates for a timetable slot."""
    slot = db.get(TimetableSlot, slot_id)
    if slot is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "Timetable slot not found.")

    absent_id = absent_staff_id or slot.staff_id
    candidates, ref_to_id = build_substitution_candidates(db, slot, absent_id)
    ranking = rank_substitution_candidates(candidates, target_subject=slot.subject)

    formatted_candidates: list[dict[str, Any]] = []
    for item in ranking["candidates"]:
        components = item["components"]
        match_val = components["subject_match"]
        match_desc = (
            "teaches the subject"
            if match_val >= 1.0
            else "teaches a related subject"
            if match_val >= 0.6
            else "approved general substitute"
        )
        explanation = (
            f"Free in this period, {match_desc}, and projected at "
            f"{item['projected_weekly_periods']}/{item['max_weekly_periods']} weekly periods."
        )
        formatted_candidates.append(
            {
                "staff_id": ref_to_id.get(item["staff_ref"], item["staff_ref"]),
                "staff_ref": item["staff_ref"],
                "staff_name": item.get("staff_name"),
                "rank": item["rank"],
                "total_score": round(item["score"] / 100.0, 4),
                "score": item["score"],
                "components": components,
                "projected_weekly_periods": item["projected_weekly_periods"],
                "max_weekly_periods": item["max_weekly_periods"],
                "tradeoffs": item.get("tradeoffs", []),
                "explanation": explanation,
            }
        )

    return {
        "slot_id": slot.id,
        "candidates": formatted_candidates,
        "excluded": ranking["excluded"],
        "recommended_staff_ref": ranking["recommended_staff_ref"],
        "no_candidate_reason": ranking["no_candidate_reason"],
        "low_confidence": ranking["low_confidence"],
    }


@router.post(
    "/substitutions/{slot_id}/suggest",
    response_model=SuggestionDetail,
    status_code=status.HTTP_201_CREATED,
)
def suggest_substitution(
    slot_id: str,
    user: Annotated[User, Depends(require_roles(*OPS_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    body: SubstitutionSuggestBody | None = None,
) -> SuggestionDetail:
    """Create a pending substitution suggestion for a timetable slot."""
    slot = db.get(TimetableSlot, slot_id)
    if slot is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "Timetable slot not found.")

    absent_id = (body.absent_staff_id if body else None) or slot.staff_id
    absent_staff = db.get(Staff, absent_id)
    if absent_staff is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "Absent staff member not found.")

    candidates, _ = build_substitution_candidates(db, slot, absent_staff.id)
    built = build_substitution_suggestion(
        slot=slot_to_ai_dict(slot),
        absent_staff_ref=absent_staff.external_id,
        candidates=candidates,
    )
    suggestion = Suggestion(
        type=SuggestionType.SUBSTITUTION.value,
        status=SuggestionStatus.PENDING.value,
        title=built["title"],
        summary=built["summary"],
        explanation=built["explanation"],
        evidence=built["evidence"],
        original_payload=built["payload"],
        created_by_id=user.id,
    )
    db.add(suggestion)
    db.flush()
    audit.record(
        db,
        actor=user,
        entity_type="suggestion",
        entity_id=suggestion.id,
        action="created",
        after={
            "status": suggestion.status,
            "type": suggestion.type,
            "source": "contract.substitutions.suggest",
        },
    )
    db.commit()
    db.refresh(suggestion)
    return _suggestion_detail(db, suggestion)


# ---------------------------------------------------------------------------
# Section 8: Resources and clashes
# ---------------------------------------------------------------------------


@router.get("/resources/clashes")
def list_resource_clashes(
    user: Annotated[User, Depends(require_roles(*OPS_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    day: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    """Detect room and staff booking overlaps across timetable slots."""
    slot_dicts, room_dicts = load_clash_inputs(db)
    clashes = detect_resource_clashes(
        slot_dicts,
        rooms=room_dicts,
        today_weekday=WEEKDAY_NAMES[DEMO_ANCHOR_DATE.weekday()],
        tomorrow_weekday=_next_school_weekday(DEMO_ANCHOR_DATE),
    )
    if day:
        clashes = [c for c in clashes if c["day"].lower() == day.strip().lower()]
    return {"items": clashes, "total": len(clashes)}


@router.post(
    "/resources/clashes/{clash_id}/suggest",
    response_model=SuggestionDetail,
    status_code=status.HTTP_201_CREATED,
)
def suggest_clash_resolution(
    clash_id: str,
    user: Annotated[User, Depends(require_roles(*OPS_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> SuggestionDetail:
    """Create a pending resolution suggestion for a detected clash."""
    slot_dicts, room_dicts = load_clash_inputs(db)
    clashes = detect_resource_clashes(
        slot_dicts,
        rooms=room_dicts,
        today_weekday=WEEKDAY_NAMES[DEMO_ANCHOR_DATE.weekday()],
        tomorrow_weekday=_next_school_weekday(DEMO_ANCHOR_DATE),
    )
    clash = next((item for item in clashes if item["id"] == clash_id), None)
    if clash is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "Resource clash not found.")

    built = build_resource_clash_suggestion(clash)
    suggestion = Suggestion(
        type=SuggestionType.RESOURCE_CLASH.value,
        status=SuggestionStatus.PENDING.value,
        title=built["title"],
        summary=built["summary"],
        explanation=built["explanation"],
        evidence=built["evidence"],
        original_payload=built["payload"],
        created_by_id=user.id,
    )
    db.add(suggestion)
    db.flush()
    audit.record(
        db,
        actor=user,
        entity_type="suggestion",
        entity_id=suggestion.id,
        action="created",
        after={
            "status": suggestion.status,
            "type": suggestion.type,
            "source": "contract.resources.clashes.suggest",
        },
    )
    db.commit()
    db.refresh(suggestion)
    return _suggestion_detail(db, suggestion)


# ---------------------------------------------------------------------------
# Section 9: Parent communication drafts and query triage
# ---------------------------------------------------------------------------


@router.post("/parents/drafts", status_code=status.HTTP_201_CREATED)
def create_parent_draft(
    request: ParentDraftCreateRequest,
    user: Annotated[User, Depends(require_roles(*CLINICAL_READ_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Create a redacted parent message draft in en, kn, or hi awaiting staff approval."""
    student = load_student(db, request.student_id)
    context = dict(request.context)
    if request.linked_suggestion_id:
        context["linked_suggestion_id"] = request.linked_suggestion_id

    provider = get_provider() if request.use_provider else None
    draft_payload = draft_parent_message(
        intent=request.intent,
        language=request.language,
        context=context,
        known_names=[student.name, student.guardian_name],
        provider=provider,
    )

    suggestion = Suggestion(
        type=SuggestionType.PARENT_MESSAGE.value,
        status=SuggestionStatus.PENDING.value,
        title=f"Parent message draft ({draft_payload['language']}): {student.external_id}",
        summary=f"Redacted {draft_payload['language']} draft for {draft_payload['intent']}.",
        explanation=draft_payload["explanation"],
        evidence=draft_payload["evidence"],
        original_payload={
            "student_id": student.id,
            "student_external_id": student.external_id,
            "language": draft_payload["language"],
            "intent": draft_payload["intent"],
            "subject": draft_payload["subject"],
            "body": draft_payload["body"],
            "redaction_applied": bool(draft_payload["redaction"]["applied"]),
        },
        created_by_id=user.id,
    )
    db.add(suggestion)
    db.flush()

    draft = MessageDraft(
        suggestion_id=suggestion.id,
        language=draft_payload["language"],
        subject=draft_payload["subject"],
        body=draft_payload["body"],
        send_status="draft",
        redaction_applied=bool(draft_payload["redaction"]["applied"]),
        translation_review_status=normalize_translation_review_status(
            draft_payload.get("translation_status")
        ),
    )
    db.add(draft)
    db.flush()

    audit.record(
        db,
        actor=user,
        entity_type="suggestion",
        entity_id=suggestion.id,
        action="created",
        after={
            "status": suggestion.status,
            "type": suggestion.type,
            "draft_id": draft.id,
            "language": draft.language,
            "source": "contract.parents.drafts.create",
        },
    )
    db.commit()
    db.refresh(draft)
    return {
        "id": draft.id,
        "suggestion_id": suggestion.id,
        "student_id": student.id,
        "language": draft.language,
        "subject": draft.subject,
        "body": draft.body,
        "redaction_applied": draft.redaction_applied,
        "review_status": draft.send_status,
        "translation_review_status": draft.translation_review_status,
        "safety": draft_payload["safety"],
    }


@router.get("/parents/drafts/{draft_id}")
def get_parent_draft(
    draft_id: str,
    user: Annotated[User, Depends(require_roles(*CLINICAL_READ_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Retrieve a parent message draft and its redaction/review status."""
    draft = db.get(MessageDraft, draft_id)
    if draft is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "Parent message draft not found.")
    return {
        "id": draft.id,
        "suggestion_id": draft.suggestion_id,
        "language": draft.language,
        "subject": draft.subject,
        "body": draft.body,
        "redaction_applied": draft.redaction_applied,
        "review_status": draft.send_status,
        "translation_review_status": draft.translation_review_status,
        "created_at": draft.created_at,
    }


@router.post("/parents/drafts/{draft_id}/send")
def send_parent_draft(
    draft_id: str,
    user: Annotated[User, Depends(require_roles(*CLINICAL_READ_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Send an approved/edited parent draft through the mock channel."""
    draft = db.get(MessageDraft, draft_id)
    if draft is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "Parent message draft not found.")

    suggestion = approval_service.get_suggestion(db, draft.suggestion_id)
    execution, event = approval_service.execute(db, suggestion, user)
    mock_record = _mock_channel.send(
        body=draft.body,
        subject=draft.subject,
        language=draft.language,
        metadata={"suggestion_id": suggestion.id, "draft_id": draft.id},
    )
    db.commit()
    db.refresh(draft)
    return {
        "draft_id": draft.id,
        "suggestion_id": suggestion.id,
        "review_status": draft.send_status,
        "execution_id": execution.id,
        "audit_event_id": event.id,
        "channel": mock_record["channel"],
        "mock_message_id": mock_record["id"],
    }


@router.post(
    "/parents/queries",
    response_model=SuggestionDetail,
    status_code=status.HTTP_201_CREATED,
)
def submit_parent_query(
    request: ParentQueryCreateRequest,
    user: Annotated[User, Depends(require_roles(*ALL_STAFF_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> SuggestionDetail:
    """Redact and triage an incoming parent query into a pending review suggestion."""
    known_names: list[str] = []
    student_ref: str | None = None
    if request.student_id:
        student = load_student(db, request.student_id)
        known_names = [student.name, student.guardian_name]
        student_ref = student.external_id

    triage = triage_parent_query(
        text=request.text,
        language=request.language,
        channel=request.channel,
        known_names=known_names,
    )
    suggestion = Suggestion(
        type=SuggestionType.PARENT_QUERY_TRIAGE.value,
        status=SuggestionStatus.PENDING.value,
        title=f"Parent query triage: {triage['category']} ({triage['priority']})",
        summary=(
            f"Suggested owner: {triage['suggested_owner_role']} "
            f"(confidence {triage['confidence']:.2f})."
        ),
        explanation=triage["explanation"],
        evidence=triage["evidence"],
        original_payload={
            "student_external_id": student_ref,
            "category": triage["category"],
            "priority": triage["priority"],
            "suggested_owner_role": triage["suggested_owner_role"],
            "confidence": triage["confidence"],
            "needs_human_review": triage["needs_human_review"],
            "escalation": triage["escalation"],
            "redacted_query": triage["redacted_text"],
            "language": triage["language"],
            "channel": triage["channel"],
        },
        created_by_id=user.id,
    )
    db.add(suggestion)
    db.flush()
    audit.record(
        db,
        actor=user,
        entity_type="suggestion",
        entity_id=suggestion.id,
        action="created",
        after={
            "status": suggestion.status,
            "type": suggestion.type,
            "category": triage["category"],
            "priority": triage["priority"],
            "source": "contract.parents.queries.create",
        },
    )
    db.commit()
    db.refresh(suggestion)
    return _suggestion_detail(db, suggestion)


@router.get("/parents/queries", response_model=SuggestionList)
def list_parent_queries(
    user: Annotated[User, Depends(require_roles(*CLINICAL_READ_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    category: Annotated[str | None, Query()] = None,
    owner: Annotated[str | None, Query()] = None,
    status_filter: Annotated[SuggestionStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> SuggestionList:
    """List triaged parent queries filtered by category, suggested owner, and status."""
    statement = select(Suggestion).where(
        Suggestion.type == SuggestionType.PARENT_QUERY_TRIAGE.value
    )
    if status_filter:
        statement = statement.where(Suggestion.status == status_filter.value)
    statement = statement.order_by(Suggestion.created_at.desc())

    rows = list(db.scalars(statement))
    if category:
        target_cat = category.strip().upper()
        rows = [
            row
            for row in rows
            if str(row.original_payload.get("category", "")).upper() == target_cat
        ]
    if owner:
        target_owner = owner.strip().lower()
        rows = [
            row
            for row in rows
            if str(row.original_payload.get("suggested_owner_role", "")).lower() == target_owner
        ]

    total = len(rows)
    start = (page - 1) * page_size
    page_rows = rows[start : start + page_size]
    return SuggestionList(
        items=[SuggestionSummary.model_validate(item) for item in page_rows],
        page=page,
        page_size=page_size,
        total=total,
    )


# ---------------------------------------------------------------------------
# Section 10: Daily digest
# ---------------------------------------------------------------------------


def _suggestion_to_digest_item(
    suggestion: Suggestion,
    *,
    scope: str,
) -> dict[str, Any]:
    payload = suggestion.original_payload or {}
    if suggestion.type == SuggestionType.ATTENDANCE_WARNING.value:
        risk_level = str(payload.get("risk", {}).get("level") or "elevated")
        urgency = {"critical": 1.0, "elevated": 0.75, "watch": 0.4}.get(risk_level, 0.75)
        reasons = [
            f"Attendance {risk_level} risk flagged",
            "Pending counselor review",
        ]
        entity_id = str(
            payload.get("student_external_id") or payload.get("student_id") or suggestion.id
        )
        impact = 0.25
        time_sensitivity = 1.0 if risk_level == "critical" else 0.7
    elif suggestion.type == SuggestionType.RESOURCE_CLASH.value:
        severity = str(suggestion.evidence.get("severity") or "high")
        urgency = {"critical": 1.0, "high": 0.85, "medium": 0.5}.get(severity, 0.85)
        class_count = len(suggestion.evidence.get("class_refs") or [])
        reasons = [f"Affects {max(class_count, 1)} class(es)", f"{severity} clash severity"]
        entity_id = str(payload.get("clash_id") or suggestion.id)
        impact = min(1.0, max(class_count, 1) / 5.0)
        time_sensitivity = 1.0 if severity == "critical" else 0.7
    elif suggestion.type == SuggestionType.SUBSTITUTION.value:
        urgency = 0.85
        reasons = ["Uncovered class period", "Coordinator assignment needed"]
        entity_id = str(payload.get("slot", {}).get("slot_ref") or suggestion.id)
        impact = 0.2
        time_sensitivity = 1.0 if scope == "today" else 0.7
    elif suggestion.type == SuggestionType.PARENT_QUERY_TRIAGE.value:
        prio = str(payload.get("priority") or "P2")
        urgency = {"P0": 1.0, "P1": 0.75, "P2": 0.5, "P3": 0.4}.get(prio, 0.5)
        reasons = [f"Triaged as {payload.get('category', 'query')}", f"Priority {prio}"]
        entity_id = suggestion.id
        impact = 0.2
        time_sensitivity = 1.0 if prio in {"P0", "P1"} else 0.4
    else:
        urgency = 0.6
        reasons = ["Pending parent draft approval", "No auto-send enabled"]
        entity_id = str(payload.get("student_id") or suggestion.id)
        impact = 0.2
        time_sensitivity = 0.7

    return {
        "id": suggestion.id,
        "linked_id": suggestion.id,
        "type": suggestion.type,
        "entity_id": entity_id,
        "title": suggestion.title,
        "status": suggestion.status,
        "scope": scope,
        "urgency": urgency,
        "impact": impact,
        "time_sensitivity": time_sensitivity,
        "confidence": 1.0 if suggestion.evidence else 0.7,
        "effort": 0.7,
        "reasons": reasons,
        "created_at": suggestion.created_at.isoformat(),
    }


@router.get("/digest")
def get_daily_digest(
    user: Annotated[User, Depends(require_roles(*CLINICAL_READ_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    target_date: Annotated[date, Query(alias="date")] = DEMO_ANCHOR_DATE,
) -> dict[str, Any]:
    """Compute ranked today and preview daily digest items."""
    today_weekday = WEEKDAY_NAMES[target_date.weekday()]
    tomorrow_weekday = _next_school_weekday(target_date)

    pending_suggestions = list(
        db.scalars(
            select(Suggestion).where(Suggestion.status == SuggestionStatus.PENDING.value)
        )
    )
    digest_inputs: list[dict[str, Any]] = [
        _suggestion_to_digest_item(item, scope="today") for item in pending_suggestions
    ]

    slot_dicts, room_dicts = load_clash_inputs(db)
    clashes = detect_resource_clashes(
        slot_dicts,
        rooms=room_dicts,
        today_weekday=today_weekday,
        tomorrow_weekday=tomorrow_weekday,
    )
    for clash in clashes:
        scope = "preview" if clash["day"].lower() == tomorrow_weekday.lower() else "today"
        severity = clash["severity"]
        urgency = {"critical": 1.0, "high": 0.85, "medium": 0.5}.get(severity, 0.5)
        class_count = len(clash["class_refs"])
        digest_inputs.append(
            {
                "id": clash["id"],
                "linked_id": None,
                "type": SuggestionType.RESOURCE_CLASH.value,
                "entity_id": clash["id"],
                "title": clash["title"],
                "status": "pending",
                "scope": scope,
                "urgency": urgency,
                "impact": min(1.0, max(class_count, 1) / 5.0),
                "time_sensitivity": 1.0 if scope == "today" else 0.7,
                "confidence": 1.0,
                "effort": 0.7,
                "reasons": [
                    f"Affects {max(class_count, 1)} class(es)",
                    f"Scheduled on {clash['day']} at {clash['start_time']}",
                ],
                "due_time": clash["start_time"],
            }
        )

    ranked = rank_daily_digest(digest_inputs)
    return {
        "date": target_date.isoformat(),
        "today": ranked["today"],
        "preview": ranked["preview"],
    }
