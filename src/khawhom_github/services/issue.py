"""Issue operations."""

from __future__ import annotations

import asyncio
from typing import Any

from core.logger import get_logger

from ..models.repository import IssueInfo
from .repository import RepositoryError, RepositoryService


def _issue_info(issue: Any) -> IssueInfo:
    return IssueInfo(
        number=getattr(issue, "number", 0),
        title=getattr(issue, "title", ""),
        author=getattr(getattr(issue, "user", None), "login", "unknown"),
        state=getattr(issue, "state", "open"),
        url=getattr(issue, "html_url", ""),
        labels=[getattr(label, "name", "") for label in (getattr(issue, "labels", None) or [])],
        assignees=[
            getattr(user, "login", "") for user in (getattr(issue, "assignees", None) or [])
        ],
        updated_at=getattr(issue, "updated_at", None),
    )


class IssueService:
    """List and inspect repository issues."""

    def __init__(self, repositories: RepositoryService, *, log: Any = None) -> None:
        self.repositories = repositories
        self.log = log if log is not None else get_logger()

    async def list(
        self, guild_id: int, slug: str, *, state: str = "open", limit: int = 10
    ) -> list[IssueInfo]:
        """Return issues (excluding pull requests) for a repository."""
        _, gh_repo = await self.repositories.api_repository(guild_id, slug)

        def fetch() -> list[IssueInfo]:
            issues = gh_repo.get_issues(state=state, sort="updated", direction="desc")
            result: list[IssueInfo] = []
            for issue in issues:
                if getattr(issue, "pull_request", None) is not None:
                    continue
                result.append(_issue_info(issue))
                if len(result) >= limit:
                    break
            return result

        try:
            return await asyncio.to_thread(fetch)
        except Exception as exc:
            raise RepositoryError(f"Could not list issues for `{slug}`: {exc}") from exc

    async def get(self, guild_id: int, slug: str, number: int) -> IssueInfo:
        """Return issue details."""
        _, gh_repo = await self.repositories.api_repository(guild_id, slug)
        try:
            issue = await asyncio.to_thread(gh_repo.get_issue, number)
            return _issue_info(issue)
        except Exception as exc:
            raise RepositoryError(f"Could not load issue #{number} for `{slug}`: {exc}") from exc
