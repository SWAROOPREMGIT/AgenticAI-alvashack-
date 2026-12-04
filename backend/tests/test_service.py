"""Tests for AI service builder helpers."""

from app.ai.service import (
    build_attendance_warning_suggestion,
    build_parent_teacher_communication,
    build_substitution_suggestion,
)


def test_build_attendance_warning_suggestion_returns_payload() -> None:
    records = [{"status": "absent"}] * 4 + [{"status": "present"}] * 11
    suggestion = build_attendance_warning_suggestion(
        student_ref="stu_1",
        class_ref="cls_8a",
        records=records,
        window={"start": "2026-11-10", "end": "2026-12-04", "school_days": 15},
    )
    assert suggestion is not None
    assert suggestion["type"] == "attendance_warning"
    assert suggestion["status"] == "pending"
    assert suggestion["evidence"]["metrics"]["absent_days"] == 4
    assert suggestion["explanation"]
    assert suggestion["payload"]["student_ref"] == "stu_1"
    assert suggestion["payload"]["suggested_interventions"]


def test_build_attendance_warning_none_when_insufficient_data() -> None:
    records = [{"status": "absent"}] * 2 + [{"status": "present"}] * 3
    suggestion = build_attendance_warning_suggestion(
        student_ref="stu_2",
        class_ref="cls_8a",
        records=records,
        window={"start": "2026-12-01", "end": "2026-12-04", "school_days": 5},
    )
    assert suggestion is None


def test_build_substitution_suggestion_ranks_candidates() -> None:
    suggestion = build_substitution_suggestion(
        slot={"id": "slot_1", "subject": "Mathematics", "start": "09:00"},
        absent_staff_ref="stf_0",
        candidates=[
            {
                "staff_ref": "stf_a",
                "staff_name": "Teacher A",
                "is_free": True,
                "subject_qualified": True,
                "subjects": ["Mathematics"],
                "current_weekly_periods": 10,
            },
            {
                "staff_ref": "stf_b",
                "staff_name": "Teacher B",
                "is_free": True,
                "subject_qualified": False,
                "approved_general_substitute": True,
                "subjects": [],
                "current_weekly_periods": 8,
            },
        ],
    )
    assert suggestion["type"] == "substitution"
    assert suggestion["payload"]["recommended_staff_ref"] == "stf_a"
    assert suggestion["evidence"]["recommended"]["components"]["subject_match"] == 1.0
    assert "Teacher A" in suggestion["explanation"]


def test_build_parent_teacher_communication_is_approval_first() -> None:
    result = build_parent_teacher_communication(
        message_text="My child was absent today due to fever. Please inform the teacher.",
        language="en",
        intent="attendance_follow_up",
        known_names=["Ravi Kumar"],
        context={"absences": 1, "window_days": 5},
    )
    assert result["type"] == "parent_teacher_communication"
    assert result["status"] == "pending"
    assert result["triage"]["category"] == "ATTENDANCE"
    assert result["draft"]["language"] == "en"
    assert result["safety"]["no_auto_send"] is True
    assert result["safety"]["requires_staff_approval"] is True
    assert "Ravi Kumar" not in result["draft"]["body"]
