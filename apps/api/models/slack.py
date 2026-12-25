"""Slack approval: one workspace connection per site + the posted messages.

``SlackConnection`` mirrors ``CrmConnection`` (one row per site, Fernet-encrypted
token via services/encryption.py). ``owner_slack_user_id`` is the Slack user who
completed the OAuth install from an authenticated Beam session — the ONLY Slack
user allowed to approve or reject from Slack.

``SlackMessage`` remembers where a draft/campaign was posted so the message can be
updated (buttons removed) once the object leaves pending/draft by any path.
"""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.models.database import Base


class SlackConnection(Base):
    __tablename__ = "slack_connections"
    __table_args__ = (UniqueConstraint("site_id", name="uq_slack_connections_site"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    site_id: Mapped[str] = mapped_column(String(50), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    team_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    team_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    channel_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    channel_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    bot_user_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    owner_slack_user_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    # Encrypted bot token (services/encryption.py). Cleared on disconnect.
    access_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="connected")  # connected|error|disconnected
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SlackMessage(Base):
    __tablename__ = "slack_messages"
    __table_args__ = (
        UniqueConstraint("object_type", "object_id", name="uq_slack_messages_object"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    site_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    object_type: Mapped[str] = mapped_column(String(20), nullable=False)  # "draft" | "campaign"
    object_id: Mapped[str] = mapped_column(String(64), nullable=False)
    channel_id: Mapped[str] = mapped_column(String(32), nullable=False)
    message_ts: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
