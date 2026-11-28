"""Release operations."""

from __future__ import annotations

import asyncio
from itertools import islice
from typing import Any

from core.logger import get_logger

from ..models.repository import ReleaseInfo
from .repository import RepositoryError, RepositoryService


def _release_info(release: Any) -> ReleaseInfo:
    return ReleaseInfo(
        tag_name=getattr(release, "tag_name", ""),
        name=getattr(release, "title", "") or getattr(release, "name", ""),
        author=getattr(getattr(release, "author", None), "login", "unknown"),
        url=getattr(release, "html_url", ""),
        body=(getattr(release, "body", None) or "")[:2000],
        published_at=getattr(release, "published_at", None),
        prerelease=bool(getattr(release, "prerelease", False)),
        draft=bool(getattr(release, "draft", False)),
    )


class ReleaseService:
    """List and retrieve releases."""

    def __init__(self, repositories: RepositoryService, *, log: Any = None) -> None:
        self.repositories = repositories
        self.log = log if log is not None else get_logger()

    async def list(self, guild_id: int, slug: str, *, limit: int = 5) -> list[ReleaseInfo]:
        """Return the most recent releases."""
        _, gh_repo = await self.repositories.api_repository(guild_id, slug)

        def fetch() -> list[ReleaseInfo]:
            return [_release_info(release) for release in islice(gh_repo.get_releases(), limit)]

        try:
            return await asyncio.to_thread(fetch)
        except Exception as exc:
            raise RepositoryError(f"Could not list releases for `{slug}`: {exc}") from exc

    async def latest(self, guild_id: int, slug: str) -> ReleaseInfo:
        """Return the latest published release."""
        _, gh_repo = await self.repositories.api_repository(guild_id, slug)
        try:
            release = await asyncio.to_thread(gh_repo.get_latest_release)
            return _release_info(release)
        except Exception as exc:
            raise RepositoryError(f"No release found for `{slug}`: {exc}") from exc
