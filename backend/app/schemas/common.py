"""Shared response shapes."""

from pydantic import BaseModel, ConfigDict, Field


class Page(BaseModel):
    """Pagination metadata returned by list endpoints."""

    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total: int = Field(ge=0)


class UserBrief(BaseModel):
    """Minimal user representation embedded in other responses."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    role: str
