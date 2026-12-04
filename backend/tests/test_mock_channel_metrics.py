"""Tests for mock send channel and effort metrics."""

from app.ai.metrics import estimate_effort
from app.ai.mock_channel import MockSendChannel


def test_mock_send_channel_records_message() -> None:
    channel = MockSendChannel()
    record = channel.send(
        body="Hello parent",
        channel="sms",
        recipient_ref="guardian_1",
        subject="Update",
        language="en",
        metadata={"suggestion_id": "sug_1"},
    )
    assert record["status"] == "recorded"
    assert record["channel"] == "sms"
    assert record["recipient_ref"] == "guardian_1"
    assert record["id"].startswith("msg_")
    assert len(channel.list_messages()) == 1
    assert channel.list_messages()[0]["metadata"]["suggestion_id"] == "sug_1"


def test_mock_send_channel_rejects_empty_body() -> None:
    channel = MockSendChannel()
    try:
        channel.send(body="   ")
    except ValueError as exc:
        assert "required" in str(exc).lower()
    else:
        raise AssertionError("Expected ValueError")


def test_estimate_effort_counts_completed_only() -> None:
    result = estimate_effort(
        [
            {"type": "attendance_review", "status": "approved"},
            {"type": "parent_message_draft", "status": "edited"},
            {"type": "substitution_planning", "status": "executed"},
            {"type": "parent_query_triage", "status": "rejected"},
            {"type": "clash_resolution", "status": "pending"},
        ]
    )
    assert result["completed_items"] == 3
    assert result["rejected_items"] == 1
    # 6 + 12 + 8 = 26
    assert result["estimated_minutes_saved"] == 26
    assert result["estimated_hours_saved"] == round(26 / 60, 2)
    assert len(result["assumptions"]) >= 3
    by_type = {row["type"]: row for row in result["breakdown"]}
    assert by_type["attendance_review"]["completed_count"] == 1
    assert by_type["parent_query_triage"]["completed_count"] == 0
