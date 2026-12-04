"""FastAPI router for AI services (mountable by Task 1 platform).

Includes stateless AI utilities and DB-backed endpoints that create approval
workflow suggestions (human approval required; mock-send only via approvals).
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.communication import draft_parent_message, triage_parent_query
from app.ai.metrics import estimate_effort
from app.ai.mock_channel import MockSendChannel
from app.ai.provider import get_provider
from app.ai.redaction import RedactionPipeline
from app.ai.service import (
    build_attendance_warning_suggestion,
    build_parent_teacher_communication,
    build_substitution_suggestion,
)
from app.core.errors import ApiError
from app.core.roles import Role
from app.core.security import require_roles
from app.db.session import get_db
from app.models.approval import MessageDraft, Suggestion
from app.models.attendance import AttendanceRecord
from app.models.school import Staff, Student
from app.models.timetable import TimetableSlot
from app.models.user import User
from app.services import audit

router = APIRouter(prefix="/ai", tags=["ai"])
_mock_channel = MockSendChannel()


class RedactRequest(BaseModel):
    text: str = ""
    known_names: list[str] = Field(default_factory=list)


class AttendanceEvaluateRequest(BaseModel):
    student_ref: str
    class_ref: str
    records: list[dict[str, Any]]
    window: dict[str, Any]


class SubstitutionRankRequest(BaseModel):
    slot: dict[str, Any]
    absent_staff_ref: str
    candidates: list[dict[str, Any]] = Field(default_factory=list)


class ParentDraftRequest(BaseModel):
    intent: str = "general_update"
    language: str = "en"
    context: dict[str, Any] = Field(default_factory=dict)
    known_names: list[str] = Field(default_factory=list)
    use_provider: bool = False


class TriageRequest(BaseModel):
    text: str
    language: str = "en"
    channel: str = "app"
    known_names: list[str] = Field(default_factory=list)


class ParentTeacherCommunicationRequest(BaseModel):
    message_text: str
    language: str = "en"
    intent: str = "general_update"
    context: dict[str, Any] = Field(default_factory=dict)
    known_names: list[str] = Field(default_factory=list)
    use_provider: bool = False


class MockSendRequest(BaseModel):
    body: str
    channel: str = "mock"
    recipient_ref: str | None = None
    subject: str | None = None
    language: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class EffortRequest(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)


class AttendanceWarningCreateRequest(BaseModel):
    student_id: str
    date_from: date
    date_to: date
    include_absent: bool = True
    include_late: bool = True
    include_excused: bool = True
    use_provider: bool = False


class SubstitutionSuggestRequest(BaseModel):
    slot_id: str
    absent_staff_id: str | None = None
    limit: int = Field(default=3, ge=1, le=10)


class ParentTeacherCreateRequest(BaseModel):
    message_text: str
    language: str = "en"
    intent: str = "general_update"
    student_id: str | None = None
    use_provider: bool = False


def _normalize_translation_review_status(value: str | None) -> str:
    return "reviewed" if value == "reviewed" else "unreviewed"


def _is_subject_qualified(staff_subjects: list[str], target_subject: str) -> bool:
    target = target_subject.strip().lower()
    if not target:
        return False
    for subject in staff_subjects:
        candidate = subject.strip().lower()
        if candidate and (candidate == target or target in candidate or candidate in target):
            return True
    return False


def _load_student(db: Session, student_id: str) -> Student:
    student = db.get(Student, student_id)
    if student is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "Student not found.")
    return student


def _attendance_payload(record: AttendanceRecord) -> dict[str, Any]:
    return {"date": record.date.isoformat(), "status": record.status, "note": record.note}


def _draft_for_warning(
    student: Student, suggestion_payload: dict[str, Any], *, use_provider: bool
) -> dict[str, Any]:
    context = {
        "student_name": student.name,
        "parent_name": student.guardian_name,
        "class_name": student.class_name,
        "absences": suggestion_payload.get("metrics", {}).get("absent_days"),
        "window_days": suggestion_payload.get("metrics", {}).get("scheduled_days"),
        "date": suggestion_payload.get("window", {}).get("to"),
    }
    provider = get_provider() if use_provider else None
    return draft_parent_message(
        intent="attendance_follow_up",
        language="en",
        context=context,
        known_names=[student.name, student.guardian_name],
        provider=provider,
    )


@router.post("/redact")
def redact(request: RedactRequest) -> dict[str, Any]:
    result = RedactionPipeline().redact(request.text, known_names=request.known_names)
    return {
        "redacted_text": result.redacted_text,
        "applied": result.applied,
        "categories": result.categories,
        # token_map intentionally not returned by default in production APIs.
    }


@router.post("/attendance-warning/evaluate")
def evaluate_attendance_warning(request: AttendanceEvaluateRequest) -> dict[str, Any]:
    suggestion = build_attendance_warning_suggestion(
        student_ref=request.student_ref,
        class_ref=request.class_ref,
        records=request.records,
        window=request.window,
    )
    return {"suggestion": suggestion}


@router.post("/attendance-warning/evaluate-and-create")
def evaluate_and_create_attendance_warning(
    request: AttendanceWarningCreateRequest,
    user: Annotated[
        User,
        Depends(require_roles(Role.ADMIN.value, Role.COORDINATOR.value, Role.COUNSELOR.value)),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Evaluate attendance and create a pending suggestion (no auto-send)."""
    if request.date_from > request.date_to:
        raise ApiError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "validation_error",
            "date_from must be on or before date_to.",
        )
    student = _load_student(db, request.student_id)
    records = list(
        db.scalars(
            select(AttendanceRecord)
            .where(
                AttendanceRecord.student_id == student.id,
                AttendanceRecord.date >= request.date_from,
                AttendanceRecord.date <= request.date_to,
            )
            .order_by(AttendanceRecord.date.asc())
        )
    )
    if not records:
        raise ApiError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "validation_error",
            "No attendance records found for the selected window.",
        )

    built = build_attendance_warning_suggestion(
        student_ref=student.external_id,
        class_ref=student.class_name,
        records=[_attendance_payload(r) for r in records],
        window={"from": request.date_from.isoformat(), "to": request.date_to.isoformat()},
    )
    if built is None:
        return {"suggestion": None, "reason": "insufficient_data_or_no_risk"}

    suggestion = Suggestion(
        type=built["type"],
        status="pending",
        title=built["title"],
        summary=built["summary"],
        explanation=built["explanation"],
        evidence=built["evidence"],
        original_payload=built["payload"],
        created_by_id=user.id,
    )
    db.add(suggestion)
    db.flush()

    draft = None
    if built["payload"].get("parent_draft_required"):
        draft_payload = _draft_for_warning(
            student, built["payload"], use_provider=request.use_provider
        )
        draft = MessageDraft(
            suggestion_id=suggestion.id,
            language=draft_payload["language"],
            subject=draft_payload["subject"],
            body=draft_payload["body"],
            send_status="draft",
            redaction_applied=bool(draft_payload.get("redaction", {}).get("applied")),
            translation_review_status=_normalize_translation_review_status(
                draft_payload.get("translation_status")
            ),
        )
        db.add(draft)

    audit.record(
        db,
        actor=user,
        entity_type="suggestion",
        entity_id=suggestion.id,
        action="created",
        after={
            "status": suggestion.status,
            "type": suggestion.type,
            "source": "ai.attendance_warning.evaluate_and_create",
        },
    )
    db.commit()
    db.refresh(suggestion)
    return {
        "suggestion_id": suggestion.id,
        "status": suggestion.status,
        "message_draft_id": draft.id if draft else None,
    }


@router.post("/substitutions/rank")
def rank_substitution(request: SubstitutionRankRequest) -> dict[str, Any]:
    return {
        "suggestion": build_substitution_suggestion(
            slot=request.slot,
            absent_staff_ref=request.absent_staff_ref,
            candidates=request.candidates,
        )
    }


@router.post("/substitutions/suggest-and-create")
def suggest_and_create_substitution(
    request: SubstitutionSuggestRequest,
    user: Annotated[User, Depends(require_roles(Role.ADMIN.value, Role.COORDINATOR.value))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Create a pending substitution suggestion from timetable/staff data."""
    slot = db.get(TimetableSlot, request.slot_id)
    if slot is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "Timetable slot not found.")

    absent_staff_id = request.absent_staff_id or slot.staff_id
    absent_staff = db.get(Staff, absent_staff_id)
    if absent_staff is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "Absent staff member not found.")

    # Candidate set: all other staff with exact overlap check against slot window.
    staff_members = list(db.scalars(select(Staff).where(Staff.id != absent_staff.id)))
    busy_staff_ids = {
        s.staff_id
        for s in db.scalars(
            select(TimetableSlot).where(
                TimetableSlot.day == slot.day,
                TimetableSlot.start_time < slot.end_time,
                TimetableSlot.end_time > slot.start_time,
            )
        )
    }
    candidates = []
    for st in staff_members:
        weekly = len(list(db.scalars(select(TimetableSlot).where(TimetableSlot.staff_id == st.id))))
        is_free = st.id not in busy_staff_ids
        staff_subjects = list(st.subjects or [])
        candidates.append(
            {
                "staff_ref": st.external_id,
                "staff_name": st.name,
                "subjects": staff_subjects,
                "is_free": is_free,
                "is_absent": False,
                "on_leave": False,
                "subject_qualified": _is_subject_qualified(staff_subjects, slot.subject),
                "approved_general_substitute": False,
                "current_weekly_periods": weekly,
                "creates_clash": not is_free,
            }
        )

    built = build_substitution_suggestion(
        slot={
            "slot_ref": slot.id,
            "class_ref": slot.class_id,
            "subject": slot.subject,
            "day": slot.day,
            "start_time": slot.start_time,
            "end_time": slot.end_time,
            "room_ref": slot.room_id,
        },
        absent_staff_ref=absent_staff.external_id,
        candidates=candidates,
    )
    suggestion = Suggestion(
        type=built["type"],
        status="pending",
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
            "status": "pending",
            "type": suggestion.type,
            "source": "ai.substitutions.suggest_and_create",
        },
    )
    db.commit()
    db.refresh(suggestion)
    return {
        "suggestion_id": suggestion.id,
        "status": suggestion.status,
        "recommended_staff_ref": built["payload"].get("recommended_staff_ref"),
    }


@router.post("/parent-message/draft")
def parent_message_draft(request: ParentDraftRequest) -> dict[str, Any]:
    provider = get_provider() if request.use_provider else None
    return {
        "draft": draft_parent_message(
            intent=request.intent,
            language=request.language,
            context=request.context,
            known_names=request.known_names,
            provider=provider,
        )
    }


@router.post("/parent-query/triage")
def parent_query_triage(request: TriageRequest) -> dict[str, Any]:
    return {
        "triage": triage_parent_query(
            text=request.text,
            language=request.language,
            channel=request.channel,
            known_names=request.known_names,
        )
    }


@router.post("/parent-teacher/communicate")
def parent_teacher_communicate(request: ParentTeacherCommunicationRequest) -> dict[str, Any]:
    provider = get_provider() if request.use_provider else None
    return build_parent_teacher_communication(
        message_text=request.message_text,
        language=request.language,
        intent=request.intent,
        known_names=request.known_names,
        context=request.context,
        provider=provider,
    )


@router.post("/parent-teacher/communicate-and-create")
def parent_teacher_communicate_and_create(
    request: ParentTeacherCreateRequest,
    user: Annotated[
        User,
        Depends(
            require_roles(
                Role.ADMIN.value,
                Role.COORDINATOR.value,
                Role.COUNSELOR.value,
                Role.TEACHER.value,
            )
        ),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Triage + draft parent-teacher communication and create pending suggestions.

    No auto-send. Draft is stored for staff review/approval.
    """
    known_names: list[str] = []
    context: dict[str, Any] = {}
    student = None
    if request.student_id:
        student = _load_student(db, request.student_id)
        known_names = [student.name, student.guardian_name]
        context = {
            "student_name": student.name,
            "parent_name": student.guardian_name,
            "class_name": student.class_name,
        }

    built = build_parent_teacher_communication(
        message_text=request.message_text,
        language=request.language,
        intent=request.intent,
        known_names=known_names,
        context=context,
        provider=get_provider() if request.use_provider else None,
    )
    triage = built["triage"]
    draft_payload = built["draft"]

    triage_suggestion = Suggestion(
        type="parent_query_triage",
        status="pending",
        title="Parent query triage review",
        summary=f"Suggested owner: {triage.get('suggested_owner_role')} ({triage.get('priority')})",
        explanation=triage.get("explanation", "Triage suggestion generated."),
        evidence={"triage": triage, "input": {"channel": "app", "language": request.language}},
        original_payload={
            "query_ref": "inline",
            "category": triage.get("category"),
            "priority": triage.get("priority"),
            "suggested_owner_role": triage.get("suggested_owner_role"),
            "confidence": triage.get("confidence"),
            "safety_flags": (triage.get("safety") or {}).get("flags", []),
            "redacted_query": triage.get("redacted_text"),
            "language": request.language,
        },
        created_by_id=user.id,
    )
    db.add(triage_suggestion)
    db.flush()

    msg_suggestion = Suggestion(
        type="parent_message",
        status="pending",
        title="Parent-teacher message draft",
        summary="Draft reply created for staff review (no auto-send).",
        explanation=(
            "AI-assisted draft generated from redacted context. "
            "Staff review required before send."
        ),
        evidence={
            "source": "parent_teacher_communication",
            "triage_suggestion_id": triage_suggestion.id,
        },
        original_payload={
            "student_ref": student.external_id if student else None,
            "guardian_name": "[GUARDIAN_NAME]" if student else None,
            "language": draft_payload.get("language", request.language),
            "channel": "mock",
            "subject": draft_payload.get("subject"),
            "body": draft_payload.get("body"),
            "intent": request.intent,
            "redaction_applied": bool((draft_payload.get("redaction") or {}).get("applied")),
        },
        created_by_id=user.id,
    )
    db.add(msg_suggestion)
    db.flush()

    draft = MessageDraft(
        suggestion_id=msg_suggestion.id,
        language=draft_payload.get("language", request.language),
        subject=draft_payload.get("subject", "School update"),
        body=draft_payload.get("body", ""),
        send_status="draft",
        redaction_applied=bool((draft_payload.get("redaction") or {}).get("applied")),
        translation_review_status=_normalize_translation_review_status(
            draft_payload.get("translation_status")
        ),
    )
    db.add(draft)

    audit.record(
        db,
        actor=user,
        entity_type="suggestion",
        entity_id=triage_suggestion.id,
        action="created",
        after={
            "status": "pending",
            "type": "parent_query_triage",
            "source": "ai.parent_teacher.communicate_and_create",
        },
    )
    audit.record(
        db,
        actor=user,
        entity_type="suggestion",
        entity_id=msg_suggestion.id,
        action="created",
        after={
            "status": "pending",
            "type": "parent_message",
            "source": "ai.parent_teacher.communicate_and_create",
        },
    )
    db.commit()
    return {
        "triage_suggestion_id": triage_suggestion.id,
        "message_suggestion_id": msg_suggestion.id,
        "message_draft_id": draft.id,
        "status": "pending",
        "human_approval_required": True,
        "no_auto_send": True,
    }


@router.post("/mock-send")
def mock_send(request: MockSendRequest) -> dict[str, Any]:
    return {
        "message": _mock_channel.send(
            body=request.body,
            channel=request.channel,
            recipient_ref=request.recipient_ref,
            subject=request.subject,
            language=request.language,
            metadata=request.metadata,
        )
    }


@router.post("/effort/estimate")
def effort_estimate(request: EffortRequest) -> dict[str, Any]:
    return {"metrics": estimate_effort(request.items)}
