"""Repository, commit, and contributor operations."""

from __future__ import annotations

import asyncio
from itertools import islice
from typing import Any

from core.logger import get_logger

from ..client import GitHubAppClient, GitHubClientError
from ..models.repository import ActivityEvent, CommitInfo, Installation, Repository, UserLink
from ..storage import GitHubStore


class RepositoryError(RuntimeError):
    """Base error for repository operations."""


class RepositoryNotFound(RepositoryError):
    """Raised when a repository is not connected to the guild."""


def _login(user: Any) -> str:
    return getattr(user, "login", None) or "unknown"


def _repo_to_model(repo: Any, guild_id: int, installation_id: int) -> Repository:
    return Repository(
        guild_id=guild_id,
        installation_id=installation_id,
        owner=_login(getattr(repo, "owner", None)),
        name=getattr(repo, "name", ""),
        full_name=getattr(repo, "full_name", ""),
        html_url=getattr(repo, "html_url", ""),
        default_branch=getattr(repo, "default_branch", "main") or "main",
        description=getattr(repo, "description", None),
        private=bool(getattr(repo, "private", False)),
        created_at=getattr(repo, "created_at", None),
    )


class RepositoryService:
    """Connect guilds to repositories and query repository data."""

    def __init__(
        self,
        client: GitHubAppClient,
        store: GitHubStore,
        *,
        installation_guilds: dict[int, int] | None = None,
        log: Any = None,
    ) -> None:
        self.client = client
        self.store = store
        self.installation_guilds = installation_guilds or {}
        self.log = log if log is not None else get_logger()

    async def register_installation(
        self,
        installation_id: int,
        guild_id: int,
        *,
        account_login: str | None = None,
        suspended: bool = False,
    ) -> Installation:
        """Bind a GitHub App installation to a Discord guild."""
        installation = Installation(
            installation_id=installation_id,
            guild_id=guild_id,
            account_login=account_login,
            suspended=suspended,
        )
        await self.store.upsert_installation(installation)
        return installation

    async def _installation_for(self, guild_id: int) -> int:
        if getattr(self.client, "is_token_mode", False):
            return 0
        installations = await self.store.installations_for_guild(guild_id)
        if installations:
            return installations[0].installation_id
        for installation_id, mapped_guild in self.installation_guilds.items():
            if mapped_guild == guild_id:
                installation = Installation(
                    installation_id=installation_id, guild_id=guild_id
                )
                await self.store.upsert_installation(installation)
                return installation_id
        raise RepositoryError(
            "No GitHub App installation is linked to this server. "
            "Set GITHUB_TOKEN for token auth, or configure GITHUB_INSTALLATION_GUILDS."
        )

    async def get(self, guild_id: int, slug: str) -> Repository:
        """Return a connected repository or raise :class:`RepositoryNotFound`."""
        repository = await self.store.get_repository(guild_id, slug)
        if repository is None:
            raise RepositoryNotFound(f"`{slug}` is not connected to this server.")
        return repository

    async def list(self, guild_id: int) -> list[Repository]:
        """List repositories connected to a guild."""
        return await self.store.list_repositories(guild_id)

    async def connect(
        self,
        guild_id: int,
        owner: str,
        name: str,
        installation_id: int | None = None,
        *,
        fetch: bool = True,
    ) -> Repository:
        """Connect ``owner/name`` to a guild."""
        slug = f"{owner}/{name}"
        resolved_installation = installation_id or await self._installation_for(guild_id)

        if fetch:
            existing = await self.store.get_repository(guild_id, slug)
            if existing is not None:
                record, gh_repo = await self.api_repository(guild_id, slug)
                repository = _repo_to_model(gh_repo, guild_id, record.installation_id)
            else:
                client = await self.client.github_for_installation(resolved_installation)
                gh_repo = await asyncio.to_thread(client.get_repo, slug)
                repository = _repo_to_model(gh_repo, guild_id, resolved_installation)
        else:
            repository = Repository(
                guild_id=guild_id,
                installation_id=resolved_installation,
                owner=owner,
                name=name,
                full_name=slug,
                html_url=f"https://github.com/{slug}",
            )

        await self.store.add_repository(repository)
        await self.store.record_event(
            ActivityEvent(
                guild_id=guild_id,
                repository=repository.slug,
                event_type="repository.connected",
                message=f"Connected {repository.slug}",
                url=repository.html_url,
            )
        )
        self.log.info("github.repository_connected slug={} guild={}", slug, guild_id)
        return repository

    async def disconnect(self, guild_id: int, slug: str) -> bool:
        """Disconnect a repository from a guild."""
        removed = await self.store.remove_repository(guild_id, slug)
        if removed:
            self.log.info("github.repository_disconnected slug={} guild={}", slug, guild_id)
        return removed

    async def info(self, guild_id: int, slug: str) -> Repository:
        """Return fresh repository metadata from the GitHub API."""
        record, gh_repo = await self.api_repository(guild_id, slug)
        repository = _repo_to_model(gh_repo, guild_id, record.installation_id)
        await self.store.add_repository(repository)
        return repository

    async def api_repository(self, guild_id: int, slug: str) -> tuple[Repository, Any]:
        """Return the stored record and its live PyGithub repository object."""
        record = await self.get(guild_id, slug)
        client = await self.client.github_for_installation(record.installation_id)
        try:
            gh_repo = await asyncio.to_thread(client.get_repo, slug)
        except GitHubClientError:
            raise
        except Exception as exc:
            raise RepositoryError(f"Could not load `{slug}` from GitHub: {exc}") from exc
        return record, gh_repo

    async def commits(
        self,
        guild_id: int,
        slug: str,
        *,
        branch: str | None = None,
        limit: int = 5,
    ) -> list[CommitInfo]:
        """Return recent commits for a repository."""
        record, gh_repo = await self.api_repository(guild_id, slug)

        def fetch() -> list[CommitInfo]:
            commits = gh_repo.get_commits(sha=branch or record.default_branch)
            result: list[CommitInfo] = []
            for commit in islice(commits, limit):
                detail = commit.commit
                result.append(
                    CommitInfo(
                        sha=commit.sha[:7],
                        author=_login(detail.author) if detail.author else "unknown",
                        message=(detail.message or "").splitlines()[0],
                        url=commit.html_url,
                        branch=branch or record.default_branch,
                        timestamp=detail.author.date if detail.author else None,
                    )
                )
            return result

        try:
            return await asyncio.to_thread(fetch)
        except Exception as exc:
            raise RepositoryError(f"Could not load commits for `{slug}`: {exc}") from exc

    async def contributors(self, guild_id: int, slug: str, *, limit: int = 10) -> list[dict[str, Any]]:
        """Return repository contributors."""
        _, gh_repo = await self.api_repository(guild_id, slug)

        def fetch() -> list[dict[str, Any]]:
            return [
                {"login": _login(user), "contributions": user.contributions}
                for user in islice(gh_repo.get_contributors(), limit)
            ]

        try:
            return await asyncio.to_thread(fetch)
        except Exception as exc:
            raise RepositoryError(f"Could not load contributors for `{slug}`: {exc}") from exc

    async def activity(
        self, guild_id: int, *, slug: str | None = None, limit: int = 10
    ) -> list[ActivityEvent]:
        """Return recorded activity for a guild or one repository."""
        return await self.store.list_events(guild_id, limit=limit, repository=slug)

    async def link_user(self, link: UserLink) -> None:
        """Map a Discord user to a GitHub login."""
        await self.store.link_user(link)

    async def get_user_link(self, guild_id: int, discord_id: int) -> UserLink | None:
        """Return the GitHub login mapped to a Discord user."""
        return await self.store.get_user_link(guild_id, discord_id)
