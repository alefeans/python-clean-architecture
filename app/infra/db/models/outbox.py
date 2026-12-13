from datetime import datetime
from uuid import UUID

from sqlalchemy import Column, DateTime, Index, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class OutboxEvent(SQLModel, table=True):
    __tablename__ = "outbox_events"
    __table_args__ = (Index("ix_outbox_pending", "created_at", "id"),)

    id: UUID = Field(primary_key=True)
    event_type: str
    version: int
    payload: dict = Field(sa_type=JSONB)
    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=func.now()),
    )
