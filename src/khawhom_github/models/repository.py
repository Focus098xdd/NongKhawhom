"""Validated data models for the GitHub module."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

DEFAULT_EVENTS: frozenset[str] = frozenset(
    {
        "push",
        "pull_request",
        "issues",
        "release",
        "workflow_run",
        "deployment_status",
    }
)


class Installation(BaseModel):
    """A GitHub App installation bound to a Discord guild."""

    installation_id: int
    guild_id: int
    account_login: str | None = None
    suspended: bool = False


class Repository(BaseModel):
    """A GitHub repository connected to a Discord guild."""

    guild_id: int
    installation_id: int
    owner: str
    name: str
    full_name: str = ""
    html_url: str = ""
    default_branch: str = "main"
    description: str | None = None
    private: bool = False
    created_at: datetime | None = None

    @property
    def slug(self) -> str:
        """Return ``owner/name``."""
        return f"{self.owner}/{self.name}"


class NotificationConfig(BaseModel):
    """Per-guild notification preferences."""

    guild_id: int
    channel_id: int | None = None
    enabled_events: set[str] = Field(default_factory=lambda: set(DEFAULT_EVENTS))
    mention_role_id: int | None = None
    mention_user_ids: set[int] = Field(default_factory=set)
    format: str = "embed"

    def allows(self, event_type: str) -> bool:
        """Return whether notifications are enabled for ``event_type``."""
        return event_type in self.enabled_events


class UserLink(BaseModel):
    """A Discord-to-GitHub user mapping."""

    guild_id: int
    discord_id: int
    github_login: str


class CommitInfo(BaseModel):
    """A single commit."""

    sha: str
    author: str
    message: str
    url: str
    branch: str = "main"
    timestamp: datetime | None = None


class PullRequestInfo(BaseModel):
    """A pull request summary."""

    number: int
    title: str
    author: str
    state: str
    url: str
    merged: bool = False
    draft: bool = False
    review_state: str | None = None
    check_state: str | None = None
    updated_at: datetime | None = None


class IssueInfo(BaseModel):
    """An issue summary."""

    number: int
    title: str
    author: str
    state: str
    url: str
    labels: list[str] = Field(default_factory=list)
    assignees: list[str] = Field(default_factory=list)
    updated_at: datetime | None = None


class ReleaseInfo(BaseModel):
    """A release summary."""

    tag_name: str
    name: str
    author: str
    url: str
    body: str = ""
    published_at: datetime | None = None
    prerelease: bool = False
    draft: bool = False


class ActivityEvent(BaseModel):
    """A recorded repository activity item."""

    guild_id: int
    repository: str
    event_type: str
    message: str
    url: str = ""
    timestamp: datetime | None = None


class WebhookDelivery(BaseModel):
    """A validated, parsed GitHub webhook delivery."""

    delivery_id: str
    event_type: str
    installation_id: int | None = None
    repository: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
