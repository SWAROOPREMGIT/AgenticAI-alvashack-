"""Convenience builders that shape AI outputs for Task 1 integration.

These functions do not write to the database. They return dicts that match the
contract's suggestion/evidence/explanation expectations.
"""

from __future__ import annotations

from typing import Any

from app.ai.communication import draft_parent_message, triage_parent_query
from app.ai.explanations import build_explanation
from app.ai.scoring import (
    compute_attendance_metrics,
    detect_resource_clashes,
    rank_daily_digest,
    rank_substitution_candidates,
    score_attendance_risk,
    suggest_attendance_interventions,
)


def build_attendance_warning_suggestion(
    *,
    student_ref: str,
    class_ref: str,
    records: list[dict[str, Any]],
    window: dict[str, Any],
) -> dict[str, Any] | None:
    """Build an attendance_warning suggestion payload from records.

    Returns None when there is insufficient data (no warning created).
    """
    metrics = compute_attendance_metrics(records)
    risk = score_attendance_risk(metrics)
    if risk.get("insufficient_data"):
        return None
    if risk.get("level") == "none":
        return None

    thresholds_triggered = []
    if metrics["absence_rate"] >= 0.25:
        thresholds_triggered.append(
            {
                "metric": "absence_rate",
                "observed": metrics["absence_rate"],
                "threshold": 0.25,
                "level": "elevated" if metrics["absence_rate"] < 0.30 else "critical",
            }
        )
    if metrics["unexcused_rate"] >= 0.20:
        thresholds_triggered.append(
            {
                "metric": "unexcused_rate",
                "observed": metrics["unexcused_rate"],
                "threshold": 0.20,
                "level": "elevated" if metrics["unexcused_rate"] < 0.30 else "critical",
            }
        )

    evidence = {
        "window": window,
        "metrics": metrics,
        "thresholds": thresholds_triggered,
        "signals": risk["signals"],
    }
    explanation = build_explanation("attendance_warning", evidence)
    interventions = suggest_attendance_interventions(risk["level"])
    return {
        "type": "attendance_warning",
        "status": "pending",
        "title": "Attendance support review needed",
        "summary": (
            f"Attendance pattern shows {risk['level']} risk "
            f"({metrics['absent_days']} absences in {metrics['scheduled_days']} school days)."
        ),
        "explanation": explanation,
        "evidence": evidence,
        "priority": {"watch": "medium", "elevated": "high", "critical": "critical"}.get(
            risk["level"], "low"
        ),
        "confidence": 1.0 if not risk.get("all_excused") else 0.8,
        "assigned_role": "counselor",
        "payload": {
            "student_ref": student_ref,
            "class_ref": class_ref,
            "window": window,
            "metrics": metrics,
            "risk": {
                "score": risk["score"],
                "level": risk["level"],
                "signals": risk["signals"],
            },
            "suggested_interventions": interventions,
            "parent_draft_required": not risk.get("all_excused", False),
            "suppression_reason": "medical_or_all_excused" if risk.get("all_excused") else None,
        },
    }


def build_substitution_suggestion(
    *,
    slot: dict[str, Any],
    absent_staff_ref: str,
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a substitution suggestion payload from candidate data."""
    ranking = rank_substitution_candidates(candidates, target_subject=str(slot.get("subject", "")))
    recommended = ranking["candidates"][0] if ranking["candidates"] else None
    evidence = {
        "slot": slot,
        "absent_staff_ref": absent_staff_ref,
        "recommended": recommended,
        "candidates": ranking["candidates"],
        "excluded": ranking["excluded"],
        "no_candidate_reason": ranking["no_candidate_reason"],
    }
    explanation = (
        build_explanation("substitution", evidence)
        if recommended
        else "No eligible substitute was found for this slot. Coordinator review is required to assign cover manually."  # noqa: E501
    )
    priority = "high" if not recommended else "medium"
    return {
        "type": "substitution",
        "status": "pending",
        "title": f"Substitution needed for {slot.get('subject', 'class')}",
        "summary": (
            f"Recommended substitute: {recommended['staff_ref']}"
            if recommended
            else "No eligible substitute found."  # noqa: E501
        ),
        "explanation": explanation,
        "evidence": evidence,
        "priority": priority,
        "confidence": 0.9 if recommended and not ranking["low_confidence"] else 0.5,
        "assigned_role": "coordinator",
        "payload": {
            "slot": slot,
            "absent_staff_ref": absent_staff_ref,
            "candidates": ranking["candidates"],
            "recommended_staff_ref": ranking["recommended_staff_ref"],
            "no_candidate_reason": ranking["no_candidate_reason"],
            "low_confidence": ranking["low_confidence"],
        },
    }


def build_parent_teacher_communication(
    *,
    message_text: str,
    language: str = "en",
    intent: str = "general_update",
    known_names: list[str] | None = None,
    context: dict[str, Any] | None = None,
    provider: Any | None = None,
) -> dict[str, Any]:
    """Support parent-to-teacher AI communication (approval-first).

    Returns triage for the incoming message and a safe draft reply/suggested
    message. No message is sent automatically.
    """
    triage = triage_parent_query(text=message_text, language=language, known_names=known_names)
    safe_intent = (
        intent
        if intent
        in {
            "meeting_request",
            "general_update",
            "academic_progress",
            "attendance_follow_up",
            "behaviour_discussion",
            "health_follow_up",
        }
        else "general_update"
    )  # noqa: E501
    draft = draft_parent_message(
        intent=safe_intent,
        language=language,
        context=context or {},
        known_names=known_names,
        provider=provider,
    )
    return {
        "type": "parent_teacher_communication",
        "status": "pending",
        "triage": triage,
        "draft": draft,
        "safety": {
            "no_auto_send": True,
            "requires_staff_approval": True,
            "human_approval_required": True,
        },
    }


def build_resource_clash_suggestion(clash: dict[str, Any]) -> dict[str, Any]:
    """Build a resource_clash suggestion payload from a detected clash."""
    recommended = clash.get("recommended_option") or {}
    evidence = {
        "clash_id": clash.get("id"),
        "kind": clash.get("kind"),
        "severity": clash.get("severity"),
        "room": clash.get("entity_name"),
        "resource": clash.get("entity_name"),
        "entity_ref": clash.get("entity_ref"),
        "day": clash.get("day"),
        "start": clash.get("start_time"),
        "end": clash.get("end_time"),
        "class_refs": clash.get("class_refs", []),
        "slot_ids": clash.get("slot_ids", []),
        "recommended_option": recommended,
        "resolution_options": clash.get("resolution_options", []),
    }
    explanation = build_explanation("resource_clash", evidence)
    return {
        "type": "resource_clash",
        "status": "pending",
        "title": clash.get("title") or "Resource booking clash detected",
        "summary": (
            f"{clash.get('severity', 'medium').capitalize()} {clash.get('kind', 'room')} clash "
            f"on {clash.get('day')} {clash.get('start_time')}-{clash.get('end_time')}; "
            f"recommended: {recommended.get('title', 'manual coordinator review')}."
        ),
        "explanation": explanation,
        "evidence": evidence,
        "priority": clash.get("severity", "medium"),
        "confidence": 1.0 if recommended else 0.7,
        "assigned_role": "coordinator",
        "payload": {
            "clash_id": clash.get("id"),
            "kind": clash.get("kind"),
            "day": clash.get("day"),
            "start_time": clash.get("start_time"),
            "end_time": clash.get("end_time"),
            "slot_ids": clash.get("slot_ids", []),
            "recommended_option": recommended,
            "resolution_options": clash.get("resolution_options", []),
        },
    }


__all__ = [
    "build_attendance_warning_suggestion",
    "build_parent_teacher_communication",
    "build_resource_clash_suggestion",
    "build_substitution_suggestion",
    "detect_resource_clashes",
    "rank_daily_digest",
]
