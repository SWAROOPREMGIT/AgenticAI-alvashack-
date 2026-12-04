"""Audit event response models."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.core.time import UtcTimestamp


class AuditActor(BaseModel):
    """Actor snapshot captured when the event was written."""

    id: str | None
    name: str
    role: str


class AuditEventRead(BaseModel):
    """One immutable audit event."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    entity_type: str
    entity_id: str
    action: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    created_at: UtcTimestamp
    actor_id: str | None = Field(exclude=True)
    actor_name: str = Field(exclude=True)
    actor_role: str = Field(exclude=True)

    @computed_field
    @property
    def actor(self) -> AuditActor:
        """Return the stored actor snapshot as a nested object."""
        return AuditActor(id=self.actor_id, name=self.actor_name, role=self.actor_role)


class AuditList(BaseModel):
    """Paginated audit log response."""

    items: list[AuditEventRead]
    page: int
    page_size: int
    total: int
