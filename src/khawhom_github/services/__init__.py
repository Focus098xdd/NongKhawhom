"""GitHub business logic services."""

from __future__ import annotations

from typing import Any

from ..client import GitHubAppClient
from ..config import GitHubSettings
from ..storage import GitHubStore
from .issue import IssueService
from .pull_request import PullRequestService
from .release import ReleaseService
from .repository import RepositoryError, RepositoryNotFound, RepositoryService


class GitHubServices:
    """Container holding all GitHub service instances."""

    def __init__(
        self,
        client: GitHubAppClient,
        store: GitHubStore,
        settings: GitHubSettings,
        *,
        log: Any = None,
    ) -> None:
        self.repositories = RepositoryService(
            client,
            store,
            installation_guilds=settings.installation_guilds,
            log=log,
        )
        self.pull_requests = PullRequestService(self.repositories, log=log)
        self.issues = IssueService(self.repositories, log=log)
        self.releases = ReleaseService(self.repositories, log=log)


__all__ = [
    "GitHubServices",
    "RepositoryService",
    "PullRequestService",
    "IssueService",
    "ReleaseService",
    "RepositoryError",
    "RepositoryNotFound",
]
