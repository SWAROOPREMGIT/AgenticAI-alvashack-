"""Approval workflow request and response models."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.time import UtcTimestamp
from app.schemas.audit import AuditEventRead
from app.schemas.common import UserBrief


class MessageDraftRead(BaseModel):
    """A parent message draft linked to a suggestion."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    language: str
    subject: str
    body: str
    send_status: str
    redaction_applied: bool
    translation_review_status: str
    created_at: UtcTimestamp


class SuggestionSummary(BaseModel):
    """List representation of a suggestion."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    type: str
    status: str
    title: str
    summary: str
    explanation: str
    evidence: dict[str, Any]
    created_at: UtcTimestamp
    decided_at: UtcTimestamp | None
    decided_by: UserBrief | None
    assigned_to: UserBrief | None


class SuggestionDetail(SuggestionSummary):
    """Full suggestion with payloads and linked records."""

    original_payload: dict[str, Any]
    edited_payload: dict[str, Any] | None
    created_by: UserBrief | None
    executed_at: UtcTimestamp | None
    message_drafts: list[MessageDraftRead]
    audit_events: list[AuditEventRead] = []


class SuggestionList(BaseModel):
    """Paginated approval inbox response."""

    items: list[SuggestionSummary]
    page: int
    page_size: int
    total: int


class ApproveRequest(BaseModel):
    """Optional reviewer note supplied when approving."""

    note: str | None = Field(default=None, max_length=1000)


class EditRequest(BaseModel):
    """Replacement payload supplied when editing and approving."""

    payload: dict[str, Any]
    note: str | None = Field(default=None, max_length=1000)


class RejectRequest(BaseModel):
    """Reason supplied when rejecting."""

    reason: str | None = Field(default=None, max_length=1000)


class ExecutionRead(BaseModel):
    """Mock channel execution record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    suggestion_id: str
    channel: str
    payload: dict[str, Any]
    created_at: UtcTimestamp


class ExecuteResponse(BaseModel):
    """Result of executing an approved or edited suggestion."""

    execution: ExecutionRead
    audit_event_id: str
    suggestion: SuggestionDetail
