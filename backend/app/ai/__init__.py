"""AI and ML package for School Ops Copilot.

Provides PII redaction, deterministic scoring, explanation building,
draft generation, triage, mock delivery, and effort metrics.
"""

from app.ai.communication import draft_parent_message, triage_parent_query
from app.ai.explanations import build_explanation
from app.ai.metrics import estimate_effort
from app.ai.mock_channel import MockSendChannel
from app.ai.provider import get_provider
from app.ai.redaction import RedactionPipeline
from app.ai.scoring import detect_resource_clashes, rank_daily_digest
from app.ai.service import (
    build_attendance_warning_suggestion,
    build_parent_teacher_communication,
    build_resource_clash_suggestion,
    build_substitution_suggestion,
)

__all__ = [
    "MockSendChannel",
    "RedactionPipeline",
    "build_attendance_warning_suggestion",
    "build_explanation",
    "build_parent_teacher_communication",
    "build_resource_clash_suggestion",
    "build_substitution_suggestion",
    "detect_resource_clashes",
    "draft_parent_message",
    "estimate_effort",
    "get_provider",
    "rank_daily_digest",
    "triage_parent_query",
]
