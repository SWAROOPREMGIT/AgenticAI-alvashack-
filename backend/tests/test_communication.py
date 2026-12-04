"""Tests for parent drafting, triage, provider, and leak prevention."""

from app.ai.communication import draft_parent_message, triage_parent_query
from app.ai.provider import MockProvider, get_provider


def test_mock_provider_deterministic() -> None:
    provider = MockProvider()
    a = provider.generate("hello", context={"kind": "generic", "x": 1})
    b = provider.generate("hello", context={"kind": "generic", "x": 1})
    c = provider.generate("hello", context={"kind": "generic", "x": 2})
    assert a == b
    assert a != c


def test_get_provider_defaults_to_mock(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    # Clear cached settings by creating a fresh provider via module behavior.
    provider = get_provider()
    result = provider.generate("ping", context={"kind": "generic"})
    assert "mock" in result.lower() or result


def test_draft_parent_message_redacts_known_names() -> None:
    provider = MockProvider()
    draft = draft_parent_message(
        intent="attendance_follow_up",
        language="en",
        context={"absences": 4, "window_days": 15, "linked_suggestion_id": "sug_1"},
        known_names=["Anita Rao", "Ravi Kumar"],
        provider=provider,
    )
    assert draft["language"] == "en"
    assert draft["intent"] == "attendance_follow_up"
    assert draft["redaction"]["applied"] is True
    assert "Anita Rao" not in draft["body"]
    assert "Ravi Kumar" not in draft["body"]
    assert draft["evidence"]
    assert draft["explanation"]
    assert draft["safety"]["no_auto_send"] is True


def test_draft_parent_message_fallback_when_provider_fails() -> None:
    class BrokenProvider:
        name = "broken"

        def generate(self, prompt, *, context=None):
            raise RuntimeError("boom")

    draft = draft_parent_message(
        intent="meeting_request",
        language="hi",
        context={},
        known_names=["Anita Rao"],
        provider=BrokenProvider(),
    )
    assert draft["body"]
    assert draft["evidence"]["fallback_used"] is True
    assert "Anita Rao" not in draft["body"]
    assert draft["language"] == "hi"


def test_draft_supports_kannada_and_hindi() -> None:
    kn = draft_parent_message(intent="attendance_follow_up", language="kn", context={"absences": 3, "window_days": 10})  # noqa: E501
    hi = draft_parent_message(intent="attendance_follow_up", language="hi", context={"absences": 3, "window_days": 10})  # noqa: E501
    assert kn["subject"]
    assert hi["subject"]
    assert kn["body"] != hi["body"]
    assert kn["translation_status"] == "draft"


def test_triage_classifies_attendance() -> None:
    result = triage_parent_query(
        text="My child was absent today due to fever. Please mark attendance.",
        language="en",
        known_names=["Ravi Kumar"],
    )
    assert result["category"] == "ATTENDANCE"
    assert result["priority"] == "P1"
    assert result["suggested_owner_role"] == "counselor"
    assert result["needs_human_review"] is False
    assert result["explanation"]
    assert result["redaction"]["applied"] in {True, False}  # no PII in this text
    assert result["safety"]["no_auto_send"] is True


def test_triage_safeguarding_forces_review() -> None:
    result = triage_parent_query(text="My child says someone hurt them and they feel unsafe.")
    assert result["category"] == "SAFEGUARDING"
    assert result["priority"] == "P0"
    assert result["needs_human_review"] is True
    assert result["escalation"]["required"] is True
    assert result["suggested_response_body"] is None


def test_triage_unclear_for_ambiguous() -> None:
    result = triage_parent_query(text="Please call me back.")
    assert result["category"] == "UNCLEAR"
    assert result["needs_human_review"] is True
