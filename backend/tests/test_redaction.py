"""Tests for PII redaction pipeline."""

from app.ai.redaction import RedactionPipeline


def test_redact_email_phone_id_and_name() -> None:
    pipeline = RedactionPipeline()
    text = (
        "Parent: Anita Rao called from +91 98765 43210 about student STU-104. "
        "Email: anita.rao@example.com."
    )
    result = pipeline.redact(text, known_names=["Anita Rao"])

    assert "Anita Rao" not in result.redacted_text
    assert "anita.rao@example.com" not in result.redacted_text
    assert "+91 98765 43210" not in result.redacted_text
    assert "STU-104" not in result.redacted_text
    assert "[NAME_" in result.redacted_text
    assert "[EMAIL_1]" in result.redacted_text
    assert "[PHONE_1]" in result.redacted_text
    assert "[ID_1]" in result.redacted_text
    assert result.applied is True
    assert set(result.categories) == {"EMAIL", "ID", "NAME", "PHONE"}


def test_restore_round_trip() -> None:
    pipeline = RedactionPipeline()
    original = "Contact Ravi Kumar at ravi.kumar@example.com for STU001."
    result = pipeline.redact(original, known_names=["Ravi Kumar"])

    restored = pipeline.restore(result.redacted_text, result.token_map)
    assert restored == original


def test_contains_raw_pii_reports_leaks() -> None:
    leaks = RedactionPipeline.contains_raw_pii(
        "Hello [NAME_1] from anita@example.com", ["Anita Rao", "anita@example.com"]
    )
    assert leaks == ["anita@example.com"]


def test_redact_empty_string() -> None:
    result = RedactionPipeline().redact("")
    assert result.redacted_text == ""
    assert result.applied is False
    assert result.token_map == {}
