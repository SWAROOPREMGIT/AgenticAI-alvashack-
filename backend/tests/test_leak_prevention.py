"""Leak-prevention tests.

These tests verify that raw PII is not present in provider-bound payloads.
"""

from app.ai.communication import draft_parent_message, triage_parent_query
from app.ai.redaction import RedactionPipeline


class CapturingProvider:
    name = "capturing"

    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.contexts: list[dict] = []

    def generate(self, prompt: str, *, context=None) -> str:
        self.prompts.append(prompt)
        self.contexts.append(dict(context or {}))
        return "draft-body"


def test_redaction_removes_raw_pii_before_provider_call() -> None:
    pipeline = RedactionPipeline()
    known_names = ["Anita Rao", "Ravi Kumar"]
    raw = (
        "Parent Anita Rao (anita.rao@example.com, +91 98765 43210) "
        "asked about student STU-104 Ravi Kumar."
    )

    redacted = pipeline.redact(raw, known_names=known_names)
    outbound_payload = {
        "prompt": redacted.redacted_text,
        "context": {"note": redacted.redacted_text},
    }  # noqa: E501

    # Simulated outbound payload must not contain raw PII.
    serialized = str(outbound_payload)
    assert "Anita Rao" not in serialized
    assert "Ravi Kumar" not in serialized
    assert "anita.rao@example.com" not in serialized
    assert "+91 98765 43210" not in serialized
    assert "STU-104" not in serialized

    # Tokens are allowed; original values are recoverable only locally.
    restored = pipeline.restore(redacted.redacted_text, redacted.token_map)
    assert "Anita Rao" in restored
    assert "STU-104" in restored


def test_draft_parent_message_does_not_send_raw_names_to_provider() -> None:
    provider = CapturingProvider()
    known_names = ["Anita Rao", "Ravi Kumar"]
    draft = draft_parent_message(
        intent="attendance_follow_up",
        language="en",
        context={"absences": 3, "window_days": 15, "student_name": "Ravi Kumar"},
        known_names=known_names,
        provider=provider,
    )

    assert provider.prompts, "provider should be called"
    outbound = "\n".join(provider.prompts) + "\n" + str(provider.contexts)
    assert "Anita Rao" not in outbound
    assert "Ravi Kumar" not in outbound
    # Draft is safe to show locally; known names should not leak.
    assert "Anita Rao" not in draft["body"]
    assert "Ravi Kumar" not in draft["body"]
    assert draft["redaction"]["applied"] is True


def test_triage_and_attendance_note_redaction_prevent_pii_leaks() -> None:
    raw_note = (
        "Parent anita rao called from +91 98765 43210; "
        "student Ravi Kumar at 45 Main Street (anita.rao@example.com)."
    )
    triaged = triage_parent_query(
        text=raw_note,
        known_names=["Anita Rao", "Ravi Kumar"],
    )
    redacted_text = triaged["redacted_text"]
    for raw_pii in (
        "Anita Rao",
        "anita rao",
        "Ravi Kumar",
        "+91 98765 43210",
        "45 Main Street",
        "anita.rao@example.com",
    ):
        assert raw_pii not in redacted_text
        assert raw_pii not in triaged["explanation"]
        assert raw_pii not in triaged["rationale"]
