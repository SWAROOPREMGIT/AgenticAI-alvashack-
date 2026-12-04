"""Tests for deterministic scoring."""

from app.ai.scoring import (
    compute_attendance_metrics,
    detect_resource_clashes,
    rank_daily_digest,
    rank_substitution_candidates,
    score_attendance_risk,
    suggest_attendance_interventions,
)


def test_compute_attendance_metrics_basic() -> None:
    records = [
        {"status": "present"},
        {"status": "absent"},
        {"status": "present"},
        {"status": "late"},
        {"status": "absent"},
        {"status": "present"},
        {"status": "present"},
        {"status": "absent"},
        {"status": "present"},
        {"status": "excused"},
        {"status": "present"},
        {"status": "absent"},
        {"status": "present"},
        {"status": "present"},
        {"status": "absent"},
    ]
    metrics = compute_attendance_metrics(records)
    assert metrics["scheduled_days"] == 15
    assert metrics["absent_days"] == 5
    assert metrics["excused_days"] == 1
    assert metrics["unexcused_days"] == 4
    assert metrics["late_days"] == 1
    assert metrics["absence_rate"] == round(5 / 15, 4)
    assert metrics["current_consecutive"] == 1
    assert metrics["longest_consecutive"] == 1


def test_attendance_risk_deterministic_and_elevated() -> None:
    metrics = {
        "scheduled_days": 15,
        "absent_days": 4,
        "excused_days": 0,
        "unexcused_days": 4,
        "late_days": 1,
        "absence_rate": 0.2667,
        "unexcused_rate": 0.2667,
        "current_consecutive": 2,
        "longest_consecutive": 2,
        "recent_rate": 0.4,
        "prior_rate": 0.2,
        "trend_delta": 0.2,
    }
    first = score_attendance_risk(metrics)
    second = score_attendance_risk(metrics)
    assert first == second
    assert first["level"] == "elevated"
    assert first["score"] >= 45
    assert "declining_trend" in first["signals"]
    assert "elevated_absence_rate" in first["signals"]


def test_attendance_insufficient_data() -> None:
    result = score_attendance_risk({"scheduled_days": 8, "absence_rate": 0.5})
    assert result["level"] == "insufficient_data"
    assert result["insufficient_data"] is True


def test_all_excused_capped_to_watch() -> None:
    metrics = {
        "scheduled_days": 15,
        "absent_days": 8,
        "excused_days": 8,
        "unexcused_days": 0,
        "late_days": 0,
        "absence_rate": 0.5333,
        "unexcused_rate": 0.0,
        "current_consecutive": 8,
        "longest_consecutive": 8,
        "recent_rate": 0.6,
        "prior_rate": 0.5,
        "trend_delta": 0.1,
    }
    result = score_attendance_risk(metrics)
    assert result["level"] == "watch"
    assert result["all_excused"] is True
    assert "all_excused_capped" in result["signals"]


def test_interventions_match_level() -> None:
    watch = suggest_attendance_interventions("watch")
    critical = suggest_attendance_interventions("critical")
    assert len(watch) == 2
    assert len(critical) == 4
    assert watch[0]["owner_role"] == "teacher"
    assert critical[0]["due_in_school_days"] == 0


def test_substitution_ranking_is_deterministic() -> None:
    candidates = [
        {
            "staff_ref": "stf_b",
            "staff_name": "Teacher B",
            "is_free": True,
            "subject_qualified": True,
            "subjects": ["Mathematics"],
            "current_weekly_periods": 18,
        },
        {
            "staff_ref": "stf_a",
            "staff_name": "Teacher A",
            "is_free": True,
            "subject_qualified": True,
            "subjects": ["Mathematics"],
            "current_weekly_periods": 12,
        },
        {
            "staff_ref": "stf_c",
            "staff_name": "Teacher C",
            "is_free": False,
            "subject_qualified": True,
            "subjects": ["Mathematics"],
            "current_weekly_periods": 10,
        },
        {
            "staff_ref": "stf_d",
            "staff_name": "Teacher D",
            "is_free": True,
            "subject_qualified": False,
            "approved_general_substitute": True,
            "subjects": [],
            "current_weekly_periods": 8,
        },
    ]
    first = rank_substitution_candidates(candidates, target_subject="Mathematics")
    second = rank_substitution_candidates(candidates, target_subject="Mathematics")
    assert first == second
    assert first["recommended_staff_ref"] == "stf_a"
    assert len(first["candidates"]) == 3  # stf_c excluded (not free)
    # excluded contains stf_c
    excluded_refs = [e["staff_ref"] for e in first["excluded"]]
    assert "stf_c" in excluded_refs
    # top candidate has explainable components
    top = first["candidates"][0]
    assert top["components"]["free_period"] == 1.0
    assert top["components"]["subject_match"] == 1.0
    assert 0 <= top["components"]["workload_fairness"] <= 1
    assert top["rank"] == 1


def test_substitution_no_candidate() -> None:
    result = rank_substitution_candidates(
        [{"staff_ref": "stf_x", "is_free": False, "subject_qualified": True}],
        target_subject="Science",
    )
    assert result["recommended_staff_ref"] is None
    assert result["no_candidate_reason"] == "no_eligible_candidate"
    assert result["candidates"] == []


def test_detect_resource_clashes_ignores_back_to_back_and_ranks_resolutions() -> None:
    slots = [
        {
            "id": "slot_1",
            "day": "Monday",
            "start_time": "09:00",
            "end_time": "09:45",
            "room_id": "rm_1",
            "room_ref": "RM-08A",
            "room_name": "Room 8A",
            "staff_id": "stf_1",
            "staff_ref": "STF-001",
            "staff_name": "Teacher 001",
            "class_ref": "CLS-08A",
            "class_name": "Grade 8A",
            "subject": "Mathematics",
        },
        {
            "id": "slot_2",
            "day": "Monday",
            "start_time": "09:00",
            "end_time": "09:45",
            "room_id": "rm_1",
            "room_ref": "RM-08A",
            "room_name": "Room 8A",
            "staff_id": "stf_2",
            "staff_ref": "STF-002",
            "staff_name": "Teacher 002",
            "class_ref": "CLS-08B",
            "class_name": "Grade 8B",
            "subject": "Science",
        },
        {
            "id": "slot_3_back_to_back",
            "day": "Monday",
            "start_time": "09:45",
            "end_time": "10:30",
            "room_id": "rm_1",
            "room_ref": "RM-08A",
            "room_name": "Room 8A",
            "staff_id": "stf_1",
            "staff_ref": "STF-001",
            "staff_name": "Teacher 001",
            "class_ref": "CLS-08A",
            "class_name": "Grade 8A",
            "subject": "Mathematics",
        },
    ]
    rooms = [
        {"id": "rm_1", "external_id": "RM-08A", "name": "Room 8A", "capacity": 36},
        {"id": "rm_2", "external_id": "RM-LIB", "name": "Library", "capacity": 40},
    ]
    clashes = detect_resource_clashes(
        slots,
        rooms=rooms,
        today_weekday="Monday",
        reference_time="08:00",
    )
    assert len(clashes) == 1
    clash = clashes[0]
    assert clash["kind"] == "room"
    assert clash["severity"] == "critical"
    assert clash["recommended_option"]["action"] == "move_to_free_room"
    assert clash["recommended_option"]["suggested_room_ref"] == "RM-LIB"


def test_rank_daily_digest_dedupes_filters_pending_and_caps_groups() -> None:
    items = [
        {
            "id": "decided_1",
            "type": "attendance_warning",
            "entity_id": "stu_decided",
            "status": "approved",
            "scope": "today",
            "urgency": 1.0,
        },
        {
            "id": "today_low",
            "type": "attendance_warning",
            "entity_id": "stu_1",
            "status": "pending",
            "scope": "today",
            "urgency": 0.4,
            "impact": 0.2,
            "time_sensitivity": 0.4,
            "confidence": 1.0,
            "effort": 0.7,
            "reasons": ["Watch attendance"],
        },
        {
            "id": "today_high",
            "type": "resource_clash",
            "entity_id": "clash_1",
            "status": "pending",
            "scope": "today",
            "urgency": 1.0,
            "impact": 0.8,
            "time_sensitivity": 1.0,
            "confidence": 1.0,
            "effort": 0.7,
            "reasons": ["Affects 2 classes", "Starts within 2 hours"],
        },
        {
            "id": "dup_in_preview",
            "type": "resource_clash",
            "entity_id": "clash_1",
            "status": "pending",
            "scope": "preview",
            "urgency": 0.5,
        },
        {
            "id": "preview_only",
            "type": "substitution",
            "entity_id": "slot_9",
            "status": "pending",
            "scope": "preview",
            "urgency": 0.85,
            "impact": 0.4,
            "time_sensitivity": 0.7,
            "confidence": 0.9,
            "effort": 0.7,
            "reasons": ["Uncovered lesson", "Needed tomorrow"],
        },
    ]
    digest = rank_daily_digest(items)
    assert [item["type"] for item in digest["today"]] == ["resource_clash", "attendance_warning"]
    assert digest["today"][0]["rank"] == 1
    assert digest["today"][1]["rank"] == 2
    assert len(digest["preview"]) == 1
    assert digest["preview"][0]["type"] == "substitution"
    assert digest["preview"][0]["rank"] == 1
