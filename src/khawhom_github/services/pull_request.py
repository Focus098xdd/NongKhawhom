"""Pull request operations."""

from __future__ import annotations

import asyncio
from itertools import islice
from typing import Any

from core.logger import get_logger

from ..models.repository import PullRequestInfo
from .repository import RepositoryError, RepositoryService


def _pr_info(pull: Any, *, detailed: bool = False) -> PullRequestInfo:
    head = getattr(pull, "head", None)
    detail = PullRequestInfo(
        number=getattr(pull, "number", 0),
        title=getattr(pull, "title", ""),
        author=getattr(getattr(pull, "user", None), "login", "unknown"),
        state=getattr(pull, "state", "open"),
        url=getattr(pull, "html_url", ""),
        merged=bool(getattr(pull, "merged", False)),
        draft=bool(getattr(pull, "draft", False)),
        updated_at=getattr(pull, "updated_at", None),
    )
    if detailed:
        try:
            reviews = list(pull.get_reviews())
            if reviews:
                detail.review_state = getattr(reviews[-1], "state", None)
        except Exception:
            pass
        try:
            sha = getattr(head, "sha", None)
            if sha:
                detail.check_state = getattr(pull.repository.get_commit(sha).get_combined_status(), "state", None)
        except Exception:
            pass
    return detail


class PullRequestService:
    """List and inspect pull requests."""

    def __init__(self, repositories: RepositoryService, *, log: Any = None) -> None:
        self.repositories = repositories
        self.log = log if log is not None else get_logger()

    async def list(
        self, guild_id: int, slug: str, *, state: str = "open", limit: int = 10
    ) -> list[PullRequestInfo]:
        """Return pull requests for a connected repository."""
        _, gh_repo = await self.repositories.api_repository(guild_id, slug)

        def fetch() -> list[PullRequestInfo]:
            pulls = gh_repo.get_pulls(state=state, sort="updated", direction="desc")
            return [_pr_info(pull) for pull in islice(pulls, limit)]

        try:
            return await asyncio.to_thread(fetch)
        except Exception as exc:
            raise RepositoryError(f"Could not list pull requests for `{slug}`: {exc}") from exc

    async def get(self, guild_id: int, slug: str, number: int) -> PullRequestInfo:
        """Return pull request details including review and CI status."""
        _, gh_repo = await self.repositories.api_repository(guild_id, slug)
        try:
            pull = await asyncio.to_thread(gh_repo.get_pull, number)
            return await asyncio.to_thread(_pr_info, pull, detailed=True)
        except Exception as exc:
            raise RepositoryError(f"Could not load PR #{number} for `{slug}`: {exc}") from exc
