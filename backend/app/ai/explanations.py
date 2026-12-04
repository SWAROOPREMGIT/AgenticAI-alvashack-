"""Explanation builder for suggestion payloads.

Produces a human-readable "why" string and structured evidence summary.
Every suggestion must include non-empty evidence and explanation.
"""

from __future__ import annotations

from typing import Any


def build_explanation(suggestion_type: str, evidence: dict[str, Any]) -> str:
    """Build a human-readable explanation from structured evidence.

    The explanation cites concrete values so staff can verify the suggestion.
    """
    builders = {
        "attendance_warning": _attendance_explanation,
        "substitution": _substitution_explanation,
        "resource_clash": _resource_clash_explanation,
        "parent_message": _parent_message_explanation,
        "parent_query_triage": _triage_explanation,
        "digest_item": _digest_explanation,
    }
    builder = builders.get(suggestion_type)
    if builder is None:
        return _generic_explanation(suggestion_type, evidence)
    text = builder(evidence).strip()
    if not text:
        return _generic_explanation(suggestion_type, evidence)
    return text


def _attendance_explanation(evidence: dict[str, Any]) -> str:
    metrics = evidence.get("metrics", evidence)
    window = evidence.get("window", {})
    scheduled = metrics.get("scheduled_days", "?")
    absent = metrics.get("absent_days", "?")
    rate = metrics.get("absence_rate")
    rate_pct = f"{rate * 100:.0f}%" if isinstance(rate, (int, float)) else "?"
    consecutive = metrics.get("current_consecutive", 0)
    thresholds = evidence.get("thresholds", [])
    threshold_note = ""
    if thresholds:
        t = thresholds[0]
        observed = t.get("observed")
        limit = t.get("threshold")
        level = t.get("level", "watch")
        if isinstance(observed, (int, float)) and isinstance(limit, (int, float)):
            threshold_note = (
                f"; the {level} threshold is {limit * 100:.0f}%"
            )
        elif level:
            threshold_note = f"; {level} threshold crossed"
    signals = evidence.get("signals", [])
    trend_note = " with a declining recent trend" if "declining_trend" in signals else ""
    window_note = f" over {window.get('school_days', scheduled)} school days" if window else ""
    return (
        f"Absent on {absent} of {scheduled} school days ({rate_pct}){window_note}, "
        f"with {consecutive} consecutive recent absence day(s){trend_note}{threshold_note}."
    )


def _substitution_explanation(evidence: dict[str, Any]) -> str:
    recommended = evidence.get("recommended") or {}
    slot = evidence.get("slot", {})
    name = recommended.get("staff_name") or recommended.get("staff_ref") or "The recommended teacher"  # noqa: E501
    components = recommended.get("components", {})
    projected = recommended.get("projected_weekly_periods")
    cap = recommended.get("max_weekly_periods", 30)
    subject_match = components.get("subject_match", 0)
    if subject_match >= 1.0:
        match_text = "an exact subject match"
    elif subject_match >= 0.6:
        match_text = "a related-subject match"
    else:
        match_text = "an approved general-substitute match"

    load_text = (
        f"projected weekly load {projected}/{cap} periods"
        if isinstance(projected, int)
        else "within the weekly load cap"
    )
    period = slot.get("period") or slot.get("start") or "the affected period"
    subject = slot.get("subject") or "the class"
    tradeoffs = recommended.get("tradeoffs") or []
    tradeoff_text = ""
    if "near_weekly_load_cap" in tradeoffs:
        tradeoff_text = " Trade-off: this assignment is near the weekly load cap."
    elif "not_exact_subject_match" in tradeoffs:
        tradeoff_text = " Trade-off: this is not an exact subject match."

    return (
        f"{name} is free in {period} for {subject}, has {match_text}, and has {load_text}. "
        f"The ranking is deterministic based on free period, subject match, and workload fairness."
        f"{tradeoff_text}"
    )


def _resource_clash_explanation(evidence: dict[str, Any]) -> str:
    room = evidence.get("room") or evidence.get("resource") or "The resource"
    start = evidence.get("start", "?")
    end = evidence.get("end", "?")
    classes = evidence.get("class_refs") or evidence.get("classes") or []
    class_count = len(classes) if isinstance(classes, list) else classes
    severity = evidence.get("severity", "a")
    return (
        f"{room} has a {severity} booking clash from {start} to {end} affecting {class_count} class(es). "  # noqa: E501
        "The suggested resolution is based on the least-disruptive available option."
    )


def _parent_message_explanation(evidence: dict[str, Any]) -> str:
    intent = evidence.get("intent", "a school update")
    source = evidence.get("linked_suggestion_id") or evidence.get("source") or "staff review"
    language = evidence.get("language", "en")
    return (
        f"Drafted a {language} parent message for {intent} based on {source}. "
        "The draft uses approved template structure and requires staff approval before sending."
    )


def _triage_explanation(evidence: dict[str, Any]) -> str:
    category = evidence.get("category", "UNCLEAR")
    priority = evidence.get("priority", "P2")
    signals = evidence.get("signals") or evidence.get("matched_signals") or []
    signal_text = ", ".join(signals[:3]) if signals else "available redacted query signals"
    return (
        f"Classified as {category} ({priority}) based on {signal_text}. "
        "A staff member must review and decide before any response is sent."
    )


def _digest_explanation(evidence: dict[str, Any]) -> str:
    reasons = evidence.get("reasons") or []
    if len(reasons) >= 2:
        return f"{reasons[0]}. {reasons[1]}."
    if len(reasons) == 1:
        return str(reasons[0])
    linked = evidence.get("linked_type", "item")
    score = evidence.get("score", "?")
    return f"Prioritized {linked} with score {score} based on urgency, impact, and time sensitivity."  # noqa: E501


def _generic_explanation(suggestion_type: str, evidence: dict[str, Any]) -> str:
    keys = ", ".join(sorted(evidence.keys())[:5]) or "no evidence fields"
    return (
        f"Suggestion ({suggestion_type}) generated from available evidence ({keys}). "
        "Staff review is required before action."
    )
