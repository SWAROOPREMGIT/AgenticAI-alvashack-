"""Tests for explanation builder."""

from app.ai.explanations import build_explanation


def test_attendance_explanation_contains_evidence() -> None:
    text = build_explanation(
        "attendance_warning",
        {
            "window": {"school_days": 15},
            "metrics": {
                "scheduled_days": 15,
                "absent_days": 4,
                "absence_rate": 0.2667,
                "current_consecutive": 2,
            },
            "thresholds": [
                {
                    "metric": "absence_rate",
                    "observed": 0.2667,
                    "threshold": 0.25,
                    "level": "elevated",
                }
            ],  # noqa: E501
            "signals": ["declining_trend", "elevated_absence_rate"],
        },
    )
    assert "4 of 15" in text
    assert "27%" in text
    assert "2 consecutive" in text
    assert "25%" in text
    assert text.strip()


def test_substitution_explanation_mentions_components() -> None:
    text = build_explanation(
        "substitution",
        {
            "slot": {"subject": "Mathematics", "start": "09:00"},
            "recommended": {
                "staff_name": "Teacher A",
                "components": {"free_period": 1.0, "subject_match": 1.0, "workload_fairness": 0.6},
                "projected_weekly_periods": 18,
                "max_weekly_periods": 30,
                "tradeoffs": [],
            },
        },
    )
    assert "Teacher A" in text
    assert "free" in text.lower()
    assert "exact subject match" in text
    assert "18/30" in text


def test_generic_explanation_non_empty() -> None:
    text = build_explanation("unknown_type", {"foo": "bar"})
    assert "unknown_type" in text
    assert "foo" in text
