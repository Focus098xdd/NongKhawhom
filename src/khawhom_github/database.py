"""SQLAlchemy tables for persistent GitHub module state."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for GitHub module tables."""


class InstallationRow(Base):
    """``github_installations`` rows."""

    __tablename__ = "github_installations"

    installation_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    guild_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    account_login: Mapped[str | None] = mapped_column(String, nullable=True)
    suspended: Mapped[bool] = mapped_column(Boolean, default=False)


class RepositoryRow(Base):
    """``github_repositories`` rows."""

    __tablename__ = "github_repositories"
    __table_args__ = (
        UniqueConstraint("guild_id", "owner", "name", name="uq_github_repo_guild"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guild_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    installation_id: Mapped[int] = mapped_column(Integer, nullable=False)
    owner: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    full_name: Mapped[str] = mapped_column(String, default="")
    html_url: Mapped[str] = mapped_column(String, default="")
    default_branch: Mapped[str] = mapped_column(String, default="main")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    private: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class LinkRow(Base):
    """``github_links`` rows."""

    __tablename__ = "github_links"

    guild_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    discord_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    github_login: Mapped[str] = mapped_column(String, nullable=False)


class WebhookEventRow(Base):
    """``github_webhook_events`` rows (processed delivery IDs)."""

    __tablename__ = "github_webhook_events"

    delivery_id: Mapped[str] = mapped_column(String, primary_key=True)
    event_type: Mapped[str] = mapped_column(String, nullable=False)
    repository: Mapped[str | None] = mapped_column(String, nullable=True)
    installation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class NotificationRow(Base):
    """``github_notifications`` rows."""

    __tablename__ = "github_notifications"

    guild_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    channel_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    enabled_events: Mapped[list[str]] = mapped_column(JSON, default=list)
    mention_role_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    mention_user_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    format: Mapped[str] = mapped_column(String, default="embed")


class ActivityRow(Base):
    """``github_events`` rows."""

    __tablename__ = "github_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guild_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    repository: Mapped[str] = mapped_column(String, nullable=False)
    event_type: Mapped[str] = mapped_column(String, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str] = mapped_column(String, default="")
    timestamp: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


def create_engine(url: str) -> AsyncEngine:
    """Create an async SQLAlchemy engine for ``url``."""
    return create_async_engine(url)


async def create_tables(engine: AsyncEngine) -> None:
    """Create all GitHub module tables on ``engine``."""
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
