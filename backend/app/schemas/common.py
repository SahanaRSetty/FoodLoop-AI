"""Shared pagination and response schemas."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class ORMModel(BaseModel):
    """Base Pydantic schema configured for SQLAlchemy ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class PaginatedResponse(BaseModel, Generic[T]):
    """Standard paginated list response."""

    items: list[T]
    total: int
    limit: int
    offset: int


class MessageResponse(BaseModel):
    """Simple status message response."""

    message: str
