"""Deterministic scoring for attendance risk and substitution ranking."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def round_score(value: float) -> int:
    return int(round(value))


# ---------------------------------------------------------------------------
# Attendance risk scoring (rules-and-thresholds.md)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AttendanceThresholds:
    window_school_days: int = 15
    trend_recent_days: int = 5
    trend_prior_days: int = 10
    min_scheduled_days: int = 10
    duplicate_suppression_days: int = 7

    absence_rate_divisor: float = 0.40
    consecutive_divisor: float = 5.0
    late_divisor: float = 5.0

    weight_absence: float = 0.45
    weight_consecutive: float = 0.25
    weight_trend: float = 0.20
    weight_late: float = 0.10

    watch_score: int = 25
    elevated_score: int = 45
    critical_score: int = 70


DEFAULT_ATTENDANCE_THRESHOLDS = AttendanceThresholds()


def compute_attendance_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute attendance metrics from normalized daily records.

    Each record should contain: status ('present'|'absent'|'late'|'excused'),
    and optional scheduled (bool, default True). Only scheduled days count.
    Records should be in chronological order for consecutive calculation.
    """
    scheduled = [r for r in records if r.get("scheduled", True)]
    scheduled_days = len(scheduled)
    absent_days = sum(1 for r in scheduled if r.get("status") == "absent")
    excused_days = sum(1 for r in scheduled if r.get("status") == "excused")
    late_days = sum(1 for r in scheduled if r.get("status") == "late")
    unexcused_days = max(0, absent_days - excused_days)

    absence_rate = (absent_days / scheduled_days) if scheduled_days else 0.0
    unexcused_rate = (unexcused_days / scheduled_days) if scheduled_days else 0.0

    # consecutive absences ending at latest day
    current_consecutive = 0
    for record in reversed(scheduled):
        if record.get("status") in {"absent", "excused"}:
            current_consecutive += 1
        else:
            break

    longest_consecutive = 0
    run = 0
    for record in scheduled:
        if record.get("status") in {"absent", "excused"}:
            run += 1
            longest_consecutive = max(longest_consecutive, run)
        else:
            run = 0

    recent = scheduled[-5:]
    prior = scheduled[-15:-5] if len(scheduled) >= 15 else scheduled[:-5]
    recent_rate = (
        sum(1 for r in recent if r.get("status") in {"absent", "excused"}) / len(recent)
        if recent
        else 0.0
    )
    prior_rate = (
        sum(1 for r in prior if r.get("status") in {"absent", "excused"}) / len(prior)
        if prior
        else 0.0
    )
    trend_delta = recent_rate - prior_rate

    return {
        "scheduled_days": scheduled_days,
        "absent_days": absent_days,
        "excused_days": excused_days,
        "unexcused_days": unexcused_days,
        "late_days": late_days,
        "absence_rate": round(absence_rate, 4),
        "unexcused_rate": round(unexcused_rate, 4),
        "current_consecutive": current_consecutive,
        "longest_consecutive": longest_consecutive,
        "recent_rate": round(recent_rate, 4),
        "prior_rate": round(prior_rate, 4),
        "trend_delta": round(trend_delta, 4),
    }


def score_attendance_risk(
    metrics: dict[str, Any],
    *,
    thresholds: AttendanceThresholds = DEFAULT_ATTENDANCE_THRESHOLDS,
) -> dict[str, Any]:
    """Return risk score, level, signals, and component breakdown.

    This function is pure and deterministic.
    """
    scheduled_days = int(metrics.get("scheduled_days", 0))
    if scheduled_days < thresholds.min_scheduled_days:
        return {
            "score": 0,
            "level": "insufficient_data",
            "signals": ["insufficient_data"],
            "components": {},
            "insufficient_data": True,
        }

    absence_rate = float(metrics.get("absence_rate", 0.0))
    unexcused_rate = float(metrics.get("unexcused_rate", 0.0))
    current_consecutive = int(metrics.get("current_consecutive", 0))
    trend_delta = float(metrics.get("trend_delta", 0.0))
    late_days = int(metrics.get("late_days", 0))
    excused_days = int(metrics.get("excused_days", 0))
    absent_days = int(metrics.get("absent_days", 0))

    absence_component = clamp(absence_rate / thresholds.absence_rate_divisor)
    consecutive_component = clamp(current_consecutive / thresholds.consecutive_divisor)
    trend_component = clamp((trend_delta + 0.10) / 0.30)
    late_component = clamp(late_days / thresholds.late_divisor)

    score = round_score(
        100
        * (
            thresholds.weight_absence * absence_component
            + thresholds.weight_consecutive * consecutive_component
            + thresholds.weight_trend * trend_component
            + thresholds.weight_late * late_component
        )
    )

    signals: list[str] = []
    if absence_rate >= 0.15:
        signals.append("elevated_absence_rate")
    if current_consecutive >= 3:
        signals.append("consecutive_absences")
    if trend_delta > 0:
        signals.append("declining_trend")
    if late_days >= 2:
        signals.append("frequent_late_arrivals")
    if unexcused_rate >= 0.20:
        signals.append("high_unexcused_rate")

    level = "none"
    if (
        score >= thresholds.watch_score
        or current_consecutive >= 3
        or absence_rate >= 0.15
    ):
        level = "watch"
    if (
        score >= thresholds.elevated_score
        or current_consecutive >= 5
        or unexcused_rate >= 0.20
    ):
        level = "elevated"
    if (
        score >= thresholds.critical_score
        or current_consecutive >= 10
        or unexcused_rate >= 0.30
    ):
        level = "critical"

    all_excused = absent_days > 0 and excused_days == absent_days
    if all_excused and level in {"elevated", "critical"}:
        level = "watch"
        signals.append("all_excused_capped")

    if level == "none":
        signals = signals or ["no_risk_detected"]

    return {
        "score": score,
        "level": level,
        "signals": signals,
        "components": {
            "absence": round(absence_component, 4),
            "consecutive": round(consecutive_component, 4),
            "trend": round(trend_component, 4),
            "late": round(late_component, 4),
        },
        "insufficient_data": False,
        "all_excused": all_excused,
    }


def suggest_attendance_interventions(level: str) -> list[dict[str, Any]]:
    """Return deterministic intervention suggestions for a risk level."""
    plans = {
        "watch": [
            {
                "code": "teacher_check_in",
                "title": "Teacher check-in",
                "owner_role": "teacher",
                "due_in_school_days": 2,
                "rationale": "Early check-in can identify barriers before absences increase.",
            },
            {
                "code": "monitor_5_days",
                "title": "Monitor attendance",
                "owner_role": "counselor",
                "due_in_school_days": 5,
                "rationale": "Track whether attendance stabilizes over the next school week.",
            },
        ],
        "elevated": [
            {
                "code": "counselor_review",
                "title": "Counselor review",
                "owner_role": "counselor",
                "due_in_school_days": 1,
                "rationale": "Review the absence pattern and decide on family outreach.",
            },
            {
                "code": "parent_follow_up_draft",
                "title": "Prepare parent follow-up draft",
                "owner_role": "coordinator",
                "due_in_school_days": 1,
                "rationale": "A staff-approved message can request context and offer support.",
            },
            {
                "code": "attendance_support_plan",
                "title": "Attendance support plan",
                "owner_role": "counselor",
                "due_in_school_days": 3,
                "rationale": "Agree on practical steps to support regular attendance.",
            },
        ],
        "critical": [
            {
                "code": "same_day_counselor_contact",
                "title": "Same-day counselor contact",
                "owner_role": "counselor",
                "due_in_school_days": 0,
                "rationale": "High absence risk needs same-day human review.",
            },
            {
                "code": "notify_admin",
                "title": "Notify administrator",
                "owner_role": "admin",
                "due_in_school_days": 0,
                "rationale": "Administrator visibility is needed for critical attendance risk.",
            },
            {
                "code": "parent_message_draft",
                "title": "Prepare parent message draft",
                "owner_role": "coordinator",
                "due_in_school_days": 0,
                "rationale": "A staff-approved message can offer support and request contact.",
            },
            {
                "code": "reentry_meeting",
                "title": "Offer re-entry support meeting",
                "owner_role": "counselor",
                "due_in_school_days": 2,
                "rationale": "A meeting can agree on support for returning to regular attendance.",
            },
        ],
    }
    return [dict(item) for item in plans.get(level, [])]


# ---------------------------------------------------------------------------
# Substitution ranking (rules-and-thresholds.md)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SubstitutionWeights:
    free_period: float = 0.40
    subject_match: float = 0.35
    workload_fairness: float = 0.25
    max_weekly_periods: int = 30
    max_candidates: int = 5
    low_confidence_score: int = 50


DEFAULT_SUBSTITUTION_WEIGHTS = SubstitutionWeights()


def _subject_match_score(candidate_subjects: list[str], target_subject: str) -> float:
    target = target_subject.strip().lower()
    subjects = [s.strip().lower() for s in candidate_subjects]
    if target and target in subjects:
        return 1.0
    # Related/department match is represented by prefix/category convention
    # e.g. "math" matches "mathematics" in demo data.
    for subject in subjects:
        if target and (target in subject or subject in target):
            return 0.6
    return 0.3 if subjects == [] else 0.3


def rank_substitution_candidates(
    candidates: list[dict[str, Any]],
    *,
    target_subject: str,
    weights: SubstitutionWeights = DEFAULT_SUBSTITUTION_WEIGHTS,
) -> dict[str, Any]:
    """Rank substitution candidates deterministically.

    Candidate fields (expected):
      staff_ref, staff_name (optional), is_free, is_absent, on_leave,
      subject_qualified (bool), subjects (list[str]), current_weekly_periods (int),
      creates_clash (bool), approved_general_substitute (bool)
    """
    ranked: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    for candidate in candidates:
        staff_ref = str(candidate.get("staff_ref", ""))
        reasons: list[str] = []
        is_free = bool(candidate.get("is_free", False))
        is_absent = bool(candidate.get("is_absent", False))
        on_leave = bool(candidate.get("on_leave", False))
        qualified = bool(candidate.get("subject_qualified", False))
        approved_general = bool(candidate.get("approved_general_substitute", False))
        creates_clash = bool(candidate.get("creates_clash", False))
        current_load = int(candidate.get("current_weekly_periods", 0))
        projected = current_load + 1

        if not is_free:
            reasons.append("not_free")
        if is_absent or on_leave:
            reasons.append("absent_or_on_leave")
        if projected > weights.max_weekly_periods:
            reasons.append("over_load_cap")
        if not qualified and not approved_general:
            reasons.append("not_qualified")
        if creates_clash:
            reasons.append("creates_clash")

        eligibility = {
            "free": is_free,
            "not_absent": not (is_absent or on_leave),
            "within_load": projected <= weights.max_weekly_periods,
            "qualified": qualified or approved_general,
            "no_clash": not creates_clash,
        }

        if reasons:
            excluded.append(
                {
                    "staff_ref": staff_ref,
                    "eligible": False,
                    "reasons": reasons,
                    "eligibility": eligibility,
                }
            )
            continue

        subject_match = _subject_match_score(
            list(candidate.get("subjects", [])), target_subject
        )
        # If explicitly qualified but subjects list omitted, treat as exact/related via flag.
        if qualified and subject_match == 0.3 and candidate.get("subjects") is None:
            subject_match = 1.0
        if not qualified and approved_general:
            subject_match = 0.3

        workload_fairness = 1.0 - clamp(projected / weights.max_weekly_periods)
        total = round_score(
            100
            * (
                weights.free_period * 1.0
                + weights.subject_match * subject_match
                + weights.workload_fairness * workload_fairness
            )
        )
        ranked.append(
            {
                "staff_ref": staff_ref,
                "staff_name": candidate.get("staff_name"),
                "score": total,
                "components": {
                    "free_period": 1.0,
                    "subject_match": round(subject_match, 4),
                    "workload_fairness": round(workload_fairness, 4),
                },
                "projected_weekly_periods": projected,
                "max_weekly_periods": weights.max_weekly_periods,
                "eligibility": eligibility,
                "eligible": True,
                "tradeoffs": _tradeoffs(subject_match, projected, weights.max_weekly_periods),
            }
        )

    ranked.sort(
        key=lambda item: (
            -item["score"],
            -float(item["components"]["subject_match"]),
            item["projected_weekly_periods"],
            item["staff_ref"],
        )
    )
    ranked = ranked[: weights.max_candidates]
    for index, item in enumerate(ranked, start=1):
        item["rank"] = index

    recommended = ranked[0] if ranked else None
    low_confidence = bool(recommended and recommended["score"] < weights.low_confidence_score)
    return {
        "candidates": ranked,
        "excluded": excluded,
        "recommended_staff_ref": recommended["staff_ref"] if recommended else None,
        "no_candidate_reason": None if recommended else "no_eligible_candidate",
        "low_confidence": low_confidence,
    }


def _tradeoffs(subject_match: float, projected: int, cap: int) -> list[str]:
    notes: list[str] = []
    if subject_match < 1.0:
        notes.append("not_exact_subject_match")
    if projected >= cap - 2:
        notes.append("near_weekly_load_cap")
    return notes
