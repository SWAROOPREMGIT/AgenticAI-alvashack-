"""Administrative effort metrics.

Baselines are planning assumptions from product docs, not measured facts.
"""

from __future__ import annotations

from typing import Any

BASELINE_MINUTES: dict[str, int] = {
    "attendance_review": 6,
    "substitution_planning": 8,
    "clash_resolution": 10,
    "parent_message_draft": 12,
    "parent_query_triage": 4,
}

ASSUMPTIONS = [
    "Baselines are planning assumptions for demo comparison, not measured field data.",
    "Only approved, edited, or executed items count as completed admin work.",
    "Rejected items count as zero minutes saved but remain visible in audit history.",
    "Totals report estimated minutes and counts; they are not productivity claims.",
]


def estimate_effort(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Estimate administrative effort saved for completed suggestion items.

    Each item: {type: str, status: str}
    Supported statuses: pending, approved, edited, rejected, executed.
    """
    completed_statuses = {"approved", "edited", "executed"}
    counts: dict[str, int] = {key: 0 for key in BASELINE_MINUTES}
    saved_minutes = 0
    completed_items = 0
    rejected_items = 0

    for item in items:
        item_type = str(item.get("type", ""))
        status = str(item.get("status", ""))
        if status == "rejected":
            rejected_items += 1
            continue
        if status not in completed_statuses:
            continue
        minutes = BASELINE_MINUTES.get(item_type)
        if minutes is None:
            continue
        counts[item_type] += 1
        saved_minutes += minutes
        completed_items += 1

    return {
        "completed_items": completed_items,
        "rejected_items": rejected_items,
        "estimated_minutes_saved": saved_minutes,
        "estimated_hours_saved": round(saved_minutes / 60, 2),
        "breakdown": [
            {
                "type": item_type,
                "completed_count": count,
                "baseline_minutes_each": BASELINE_MINUTES[item_type],
                "estimated_minutes_saved": count * BASELINE_MINUTES[item_type],
            }
            for item_type, count in counts.items()
        ],
        "assumptions": list(ASSUMPTIONS),
        "method": "count_completed_items_times_baseline",
    }
