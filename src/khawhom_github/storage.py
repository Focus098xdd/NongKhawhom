"""Storage abstraction for GitHub module state.

Use :class:`MemoryStore` for local development or :class:`SqlAlchemyStore`
with a configured database URL for production.
"""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from .database import (
    ActivityRow,
    InstallationRow,
    LinkRow,
    NotificationRow,
    RepositoryRow,
    WebhookEventRow,
    create_tables,
)
from .models.repository import (
    ActivityEvent,
    Installation,
    NotificationConfig,
    Repository,
    UserLink,
)


class GitHubStore(ABC):
    """Interface implemented by all GitHub storage backends."""

    async def initialize(self) -> None:
        """Prepare the backend. No-op for in-memory storage."""

    @abstractmethod
    async def upsert_installation(self, installation: Installation) -> None: ...

    @abstractmethod
    async def get_installation(self, installation_id: int) -> Installation | None: ...

    @abstractmethod
    async def installations_for_guild(self, guild_id: int) -> list[Installation]: ...

    @abstractmethod
    async def add_repository(self, repository: Repository) -> None: ...

    @abstractmethod
    async def remove_repository(self, guild_id: int, slug: str) -> bool: ...

    @abstractmethod
    async def get_repository(self, guild_id: int, slug: str) -> Repository | None: ...

    @abstractmethod
    async def list_repositories(self, guild_id: int) -> list[Repository]: ...

    @abstractmethod
    async def all_repositories(self) -> list[Repository]: ...

    @abstractmethod
    async def link_user(self, link: UserLink) -> None: ...

    @abstractmethod
    async def get_user_link(self, guild_id: int, discord_id: int) -> UserLink | None: ...

    @abstractmethod
    async def record_delivery(
        self,
        delivery_id: str,
        event_type: str,
        repository: str | None,
        installation_id: int | None,
    ) -> bool:
        """Record a delivery; return ``False`` if it was already processed."""

    @abstractmethod
    async def get_notification_config(self, guild_id: int) -> NotificationConfig: ...

    @abstractmethod
    async def save_notification_config(self, config: NotificationConfig) -> None: ...

    @abstractmethod
    async def record_event(self, event: ActivityEvent) -> None: ...

    @abstractmethod
    async def list_events(
        self, guild_id: int, *, limit: int = 20, repository: str | None = None
    ) -> list[ActivityEvent]: ...


class MemoryStore(GitHubStore):
    """Asynchronous in-memory storage for development and tests."""

    def __init__(self) -> None:
        self._installations: dict[int, Installation] = {}
        self._repositories: dict[tuple[int, str], Repository] = {}
        self._links: dict[tuple[int, int], UserLink] = {}
        self._deliveries: set[str] = set()
        self._configs: dict[int, NotificationConfig] = {}
        self._events: list[ActivityEvent] = []
        self._lock = asyncio.Lock()

    async def upsert_installation(self, installation: Installation) -> None:
        async with self._lock:
            self._installations[installation.installation_id] = installation

    async def get_installation(self, installation_id: int) -> Installation | None:
        return self._installations.get(installation_id)

    async def installations_for_guild(self, guild_id: int) -> list[Installation]:
        return [
            item for item in self._installations.values() if item.guild_id == guild_id
        ]

    async def add_repository(self, repository: Repository) -> None:
        async with self._lock:
            self._repositories[(repository.guild_id, repository.slug)] = repository

    async def remove_repository(self, guild_id: int, slug: str) -> bool:
        async with self._lock:
            return self._repositories.pop((guild_id, slug), None) is not None

    async def get_repository(self, guild_id: int, slug: str) -> Repository | None:
        return self._repositories.get((guild_id, slug))

    async def list_repositories(self, guild_id: int) -> list[Repository]:
        return [
            repo
            for (owner_guild, _), repo in self._repositories.items()
            if owner_guild == guild_id
        ]

    async def all_repositories(self) -> list[Repository]:
        return list(self._repositories.values())

    async def link_user(self, link: UserLink) -> None:
        async with self._lock:
            self._links[(link.guild_id, link.discord_id)] = link

    async def get_user_link(self, guild_id: int, discord_id: int) -> UserLink | None:
        return self._links.get((guild_id, discord_id))

    async def record_delivery(
        self,
        delivery_id: str,
        event_type: str,
        repository: str | None,
        installation_id: int | None,
    ) -> bool:
        async with self._lock:
            if delivery_id in self._deliveries:
                return False
            self._deliveries.add(delivery_id)
            return True

    async def get_notification_config(self, guild_id: int) -> NotificationConfig:
        return self._configs.get(guild_id, NotificationConfig(guild_id=guild_id))

    async def save_notification_config(self, config: NotificationConfig) -> None:
        async with self._lock:
            self._configs[config.guild_id] = config

    async def record_event(self, event: ActivityEvent) -> None:
        async with self._lock:
            self._events.append(event)

    async def list_events(
        self, guild_id: int, *, limit: int = 20, repository: str | None = None
    ) -> list[ActivityEvent]:
        matches = [
            event
            for event in self._events
            if event.guild_id == guild_id
            and (repository is None or event.repository == repository)
        ]
        return matches[-limit:]


class SqlAlchemyStore(GitHubStore):
    """Persistent storage using SQLAlchemy's async session API."""

    def __init__(self, url: str, *, engine: AsyncEngine | None = None) -> None:
        self._engine = engine if engine is not None else create_async_engine(url)
        self._sessions = async_sessionmaker(self._engine, expire_on_commit=False)

    async def initialize(self) -> None:
        await create_tables(self._engine)

    async def close(self) -> None:
        await self._engine.dispose()

    async def upsert_installation(self, installation: Installation) -> None:
        async with self._sessions() as session:
            row = await session.get(InstallationRow, installation.installation_id)
            if row is None:
                row = InstallationRow(installation_id=installation.installation_id)
                session.add(row)
            row.guild_id = installation.guild_id
            row.account_login = installation.account_login
            row.suspended = installation.suspended
            await session.commit()

    async def get_installation(self, installation_id: int) -> Installation | None:
        async with self._sessions() as session:
            row = await session.get(InstallationRow, installation_id)
            if row is None:
                return None
            return Installation(
                installation_id=row.installation_id,
                guild_id=row.guild_id,
                account_login=row.account_login,
                suspended=row.suspended,
            )

    async def installations_for_guild(self, guild_id: int) -> list[Installation]:
        async with self._sessions() as session:
            rows = (
                await session.execute(
                    select(InstallationRow).where(InstallationRow.guild_id == guild_id)
                )
            ).scalars().all()
            return [
                Installation(
                    installation_id=row.installation_id,
                    guild_id=row.guild_id,
                    account_login=row.account_login,
                    suspended=row.suspended,
                )
                for row in rows
            ]

    async def add_repository(self, repository: Repository) -> None:
        async with self._sessions() as session:
            result = await session.execute(
                select(RepositoryRow).where(
                    RepositoryRow.guild_id == repository.guild_id,
                    RepositoryRow.owner == repository.owner,
                    RepositoryRow.name == repository.name,
                )
            )
            row = result.scalars().first()
            if row is None:
                row = RepositoryRow()
                session.add(row)
            row.guild_id = repository.guild_id
            row.installation_id = repository.installation_id
            row.owner = repository.owner
            row.name = repository.name
            row.full_name = repository.full_name
            row.html_url = repository.html_url
            row.default_branch = repository.default_branch
            row.description = repository.description
            row.private = repository.private
            row.created_at = _naive_utc(repository.created_at)
            await session.commit()

    async def remove_repository(self, guild_id: int, slug: str) -> bool:
        owner, name = _split_slug(slug)
        async with self._sessions() as session:
            result = await session.execute(
                select(RepositoryRow).where(
                    RepositoryRow.guild_id == guild_id,
                    RepositoryRow.owner == owner,
                    RepositoryRow.name == name,
                )
            )
            row = result.scalars().first()
            if row is None:
                return False
            await session.delete(row)
            await session.commit()
            return True

    async def get_repository(self, guild_id: int, slug: str) -> Repository | None:
        owner, name = _split_slug(slug)
        async with self._sessions() as session:
            result = await session.execute(
                select(RepositoryRow).where(
                    RepositoryRow.guild_id == guild_id,
                    RepositoryRow.owner == owner,
                    RepositoryRow.name == name,
                )
            )
            row = result.scalars().first()
            return _repository_from_row(row) if row is not None else None

    async def list_repositories(self, guild_id: int) -> list[Repository]:
        async with self._sessions() as session:
            rows = (
                await session.execute(
                    select(RepositoryRow).where(RepositoryRow.guild_id == guild_id)
                )
            ).scalars().all()
            return [_repository_from_row(row) for row in rows]

    async def all_repositories(self) -> list[Repository]:
        async with self._sessions() as session:
            rows = (await session.execute(select(RepositoryRow))).scalars().all()
            return [_repository_from_row(row) for row in rows]

    async def link_user(self, link: UserLink) -> None:
        async with self._sessions() as session:
            row = await session.get(
                LinkRow, (link.guild_id, link.discord_id)
            )
            if row is None:
                session.add(
                    LinkRow(
                        guild_id=link.guild_id,
                        discord_id=link.discord_id,
                        github_login=link.github_login,
                    )
                )
            else:
                row.github_login = link.github_login
            await session.commit()

    async def get_user_link(self, guild_id: int, discord_id: int) -> UserLink | None:
        async with self._sessions() as session:
            row = await session.get(LinkRow, (guild_id, discord_id))
            if row is None:
                return None
            return UserLink(
                guild_id=row.guild_id,
                discord_id=row.discord_id,
                github_login=row.github_login,
            )

    async def record_delivery(
        self,
        delivery_id: str,
        event_type: str,
        repository: str | None,
        installation_id: int | None,
    ) -> bool:
        async with self._sessions() as session:
            if await session.get(WebhookEventRow, delivery_id) is not None:
                return False
            session.add(
                WebhookEventRow(
                    delivery_id=delivery_id,
                    event_type=event_type,
                    repository=repository,
                    installation_id=installation_id,
                    received_at=datetime.now(timezone.utc).replace(tzinfo=None),
                )
            )
            await session.commit()
            return True

    async def get_notification_config(self, guild_id: int) -> NotificationConfig:
        async with self._sessions() as session:
            row = await session.get(NotificationRow, guild_id)
            if row is None:
                return NotificationConfig(guild_id=guild_id)
            return NotificationConfig(
                guild_id=row.guild_id,
                channel_id=row.channel_id,
                enabled_events=set(row.enabled_events),
                mention_role_id=row.mention_role_id,
                mention_user_ids=set(row.mention_user_ids),
                format=row.format,
            )

    async def save_notification_config(self, config: NotificationConfig) -> None:
        async with self._sessions() as session:
            row = await session.get(NotificationRow, config.guild_id)
            if row is None:
                row = NotificationRow(guild_id=config.guild_id)
                session.add(row)
            row.channel_id = config.channel_id
            row.enabled_events = sorted(config.enabled_events)
            row.mention_role_id = config.mention_role_id
            row.mention_user_ids = sorted(config.mention_user_ids)
            row.format = config.format
            await session.commit()

    async def record_event(self, event: ActivityEvent) -> None:
        async with self._sessions() as session:
            session.add(
                ActivityRow(
                    guild_id=event.guild_id,
                    repository=event.repository,
                    event_type=event.event_type,
                    message=event.message,
                    url=event.url,
                    timestamp=_naive_utc(event.timestamp),
                )
            )
            await session.commit()

    async def list_events(
        self, guild_id: int, *, limit: int = 20, repository: str | None = None
    ) -> list[ActivityEvent]:
        async with self._sessions() as session:
            statement = select(ActivityRow).where(ActivityRow.guild_id == guild_id)
            if repository is not None:
                statement = statement.where(ActivityRow.repository == repository)
            rows = (
                await session.execute(statement.order_by(ActivityRow.id.desc()).limit(limit))
            ).scalars().all()
            return [
                ActivityEvent(
                    guild_id=row.guild_id,
                    repository=row.repository,
                    event_type=row.event_type,
                    message=row.message,
                    url=row.url,
                    timestamp=row.timestamp,
                )
                for row in reversed(rows)
            ]


def _naive_utc(value: datetime | None) -> datetime | None:
    """Convert an aware datetime to naive UTC for ``TIMESTAMP`` columns."""
    if value is None or value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _split_slug(slug: str) -> tuple[str, str]:
    if "/" not in slug:
        raise ValueError(f"Repository slug must be 'owner/name', got {slug!r}")
    owner, name = slug.split("/", 1)
    return owner, name


def _repository_from_row(row: Any) -> Repository:
    return Repository(
        guild_id=row.guild_id,
        installation_id=row.installation_id,
        owner=row.owner,
        name=row.name,
        full_name=row.full_name,
        html_url=row.html_url,
        default_branch=row.default_branch,
        description=row.description,
        private=row.private,
        created_at=row.created_at,
    )
