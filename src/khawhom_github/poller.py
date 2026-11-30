"""Poll the GitHub REST API for repository activity.

Used when no webhook is configured (token-only setups). Each poll turns new
commits, pull requests, issues, releases, and finished workflow runs into
webhook-shaped deliveries and hands them to :class:`WebhookDispatcher`, so the
same handlers and notification format are used for both delivery paths.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from itertools import islice
from typing import Any, Awaitable, Callable

from core.logger import get_logger

from .client import GitHubAppClient
from .models.repository import Repository, WebhookDelivery
from .storage import GitHubStore
from .webhooks.handlers import WebhookDispatcher

# Re-check a short window before the last poll so items whose timestamps lag
# slightly behind are not missed; delivery IDs prevent duplicates.
OVERLAP = timedelta(minutes=5)
MAX_ITEMS = 30


@dataclass
class PolledItem:
    """One webhook-shaped item found by a poll."""

    delivery_id: str
    event_type: str
    payload: dict[str, Any]
    timestamp: datetime


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _login(user: Any) -> str:
    return getattr(user, "login", None) or "unknown"


def _after(value: datetime | None, since: datetime) -> bool:
    value = _utc(value)
    return value is not None and value >= since


def branch_head(gh_repo: Any) -> str:
    """Return the current head SHA of the default branch (blocking)."""
    branch = getattr(gh_repo, "default_branch", None) or "main"
    return gh_repo.get_branch(branch).commit.sha


def fetch_activity(
    gh_repo: Any, slug: str, since: datetime, log: Any, last_head: str | None = None
) -> list[PolledItem]:
    """Collect activity newer than ``since`` (blocking; run in a thread)."""
    items: list[PolledItem] = []
    sections: list[tuple[str, Callable[[], list[PolledItem]]]] = [
        ("commits", lambda: _commits(gh_repo, slug, last_head, since)),
        ("pulls", lambda: _pulls(gh_repo, slug, since)),
        ("issues", lambda: _issues(gh_repo, slug, since)),
        ("releases", lambda: _releases(gh_repo, slug, since)),
        ("workflow_runs", lambda: _workflow_runs(gh_repo, slug, since)),
    ]
    for name, fetch in sections:
        try:
            items.extend(fetch())
        except Exception as exc:  # one failing section must not hide the others
            log.warning("github.poll_section_failed repo={} section={} error={}", slug, name, exc)
    items.sort(key=lambda item: item.timestamp)
    return items


def _commits(
    gh_repo: Any, slug: str, last_head: str | None, since: datetime
) -> list[PolledItem]:
    """List commits pushed since ``last_head``.

    Commit dates are when the commit was *made*, not when it was pushed, so a
    date filter misses commits pushed later. Walk back from the branch head to
    the last head seen instead.
    """
    if last_head is None:
        return []
    branch = getattr(gh_repo, "default_branch", None) or "main"
    new: list[Any] = []
    for commit in islice(gh_repo.get_commits(sha=branch), MAX_ITEMS):
        if commit.sha == last_head:
            break
        new.append(commit)
    items = []
    for commit in reversed(new):  # oldest first
        detail = commit.commit
        author = getattr(detail, "author", None)
        login = getattr(getattr(commit, "author", None), "login", None)
        items.append(
            PolledItem(
                delivery_id=f"poll:commit:{slug}:{commit.sha}",
                event_type="push",
                payload={
                    "ref": f"refs/heads/{branch}",
                    "pusher": {"name": login or getattr(author, "name", None) or "someone"},
                    "commits": [
                        {
                            "id": commit.sha,
                            "message": detail.message or "",
                            "author": {"name": getattr(author, "name", None) or login or "unknown"},
                            "url": commit.html_url,
                        }
                    ],
                    "compare": f"{gh_repo.html_url}/commits/{branch}",
                },
                # Pushed just now; keep commits in branch order.
                timestamp=since,
            )
        )
    return items


def _pulls(gh_repo: Any, slug: str, since: datetime) -> list[PolledItem]:
    items = []
    pulls = gh_repo.get_pulls(state="all", sort="updated", direction="desc")
    for pull in islice(pulls, MAX_ITEMS):
        if not _after(pull.updated_at, since):
            break
        data = {
            "number": pull.number,
            "title": pull.title,
            "user": {"login": _login(pull.user)},
            "html_url": pull.html_url,
            # ``merged_at`` avoids PyGithub's extra request for ``merged``.
            "merged": pull.merged_at is not None,
        }
        if _after(pull.created_at, since):
            items.append(
                PolledItem(
                    f"poll:pr:{slug}:{pull.number}:opened",
                    "pull_request",
                    {"action": "opened", "pull_request": data},
                    _utc(pull.created_at),
                )
            )
        if _after(pull.closed_at, since):
            closed_at = _utc(pull.closed_at)
            items.append(
                PolledItem(
                    f"poll:pr:{slug}:{pull.number}:closed:{closed_at.isoformat()}",
                    "pull_request",
                    {"action": "closed", "pull_request": data},
                    closed_at,
                )
            )
    return items


def _issues(gh_repo: Any, slug: str, since: datetime) -> list[PolledItem]:
    items = []
    issues = gh_repo.get_issues(state="all", since=since, sort="updated", direction="desc")
    for issue in islice(issues, MAX_ITEMS):
        if getattr(issue, "pull_request", None) is not None:
            continue  # the issues API also lists pull requests
        data = {
            "number": issue.number,
            "title": issue.title,
            "user": {"login": _login(issue.user)},
            "html_url": issue.html_url,
        }
        if _after(issue.created_at, since):
            items.append(
                PolledItem(
                    f"poll:issue:{slug}:{issue.number}:opened",
                    "issues",
                    {"action": "opened", "issue": data},
                    _utc(issue.created_at),
                )
            )
        if issue.state == "closed" and _after(issue.closed_at, since):
            closed_at = _utc(issue.closed_at)
            items.append(
                PolledItem(
                    f"poll:issue:{slug}:{issue.number}:closed:{closed_at.isoformat()}",
                    "issues",
                    {"action": "closed", "issue": data},
                    closed_at,
                )
            )
    return items


def _releases(gh_repo: Any, slug: str, since: datetime) -> list[PolledItem]:
    items = []
    for release in islice(gh_repo.get_releases(), 10):
        if getattr(release, "draft", False) or not _after(release.published_at, since):
            continue
        items.append(
            PolledItem(
                f"poll:release:{slug}:{release.id}",
                "release",
                {
                    "action": "published",
                    "release": {
                        "tag_name": release.tag_name,
                        "name": release.title,
                        "body": release.body,
                        "html_url": release.html_url,
                    },
                },
                _utc(release.published_at),
            )
        )
    return items


def _workflow_runs(gh_repo: Any, slug: str, since: datetime) -> list[PolledItem]:
    items = []
    for run in islice(gh_repo.get_workflow_runs(status="completed"), 20):
        if not _after(run.updated_at, since):
            continue
        attempt = getattr(run, "run_attempt", 1)
        items.append(
            PolledItem(
                f"poll:run:{slug}:{run.id}:{attempt}",
                "workflow_run",
                {
                    "action": "completed",
                    "workflow_run": {
                        "name": run.name,
                        "conclusion": run.conclusion,
                        "head_branch": run.head_branch,
                        "html_url": run.html_url,
                    },
                },
                _utc(run.updated_at),
            )
        )
    return items


class GitHubPoller:
    """Periodically poll connected repositories and dispatch new activity."""

    def __init__(
        self,
        client: GitHubAppClient,
        store: GitHubStore,
        dispatcher: WebhookDispatcher,
        *,
        interval: float = 60.0,
        log: Any = None,
        wait_ready: Callable[[], Awaitable[Any]] | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.client = client
        self.store = store
        self.dispatcher = dispatcher
        self.interval = interval
        self.log = log if log is not None else get_logger()
        self.wait_ready = wait_ready
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._floors: dict[str, datetime] = {}
        self._cursors: dict[str, datetime] = {}
        self._heads: dict[str, str] = {}
        self._repos: dict[str, Any] = {}
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        """Start polling in the background."""
        if self._task is None:
            self._task = asyncio.create_task(self._run())
            self.log.info("github.poller_started interval={}s", self.interval)

    async def stop(self) -> None:
        """Stop polling."""
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run(self) -> None:
        if self.wait_ready is not None:
            await self.wait_ready()
        while True:
            try:
                await self.poll_once()
            except Exception as exc:
                self.log.error("github.poll_failed error={!r}", exc)
            await asyncio.sleep(self.interval)

    async def poll_once(self) -> int:
        """Poll every connected repository once; return notifications sent."""
        unique: dict[str, Repository] = {}
        for repository in await self.store.all_repositories():
            unique.setdefault(repository.slug.lower(), repository)

        sent = 0
        for key, repository in unique.items():
            now = self.clock()
            try:
                gh_repo = await self._gh_repo(key, repository)
                head = await asyncio.to_thread(branch_head, gh_repo)
                if key not in self._floors:
                    # First sight: start from now so old history is not replayed.
                    self._floors[key] = now
                    self._cursors[key] = now
                    self._heads[key] = head
                    self.log.info(
                        "github.poll_watching repo={} head={}", repository.slug, head[:7]
                    )
                    continue
                since = max(self._floors[key], self._cursors[key] - OVERLAP)
                last_head = self._heads.get(key)
                items = await asyncio.to_thread(
                    fetch_activity,
                    gh_repo,
                    repository.slug,
                    since,
                    self.log,
                    last_head if head != last_head else None,
                )
            except Exception as exc:
                self._repos.pop(key, None)
                self.log.warning("github.poll_repo_failed repo={} error={}", repository.slug, exc)
                continue
            self._cursors[key] = now
            self._heads[key] = head
            sent += await self._deliver(repository, items)
        return sent

    async def _gh_repo(self, key: str, repository: Repository) -> Any:
        gh_repo = self._repos.get(key)
        if gh_repo is None:
            client = await self.client.github_for_installation(repository.installation_id)
            gh_repo = await asyncio.to_thread(client.get_repo, repository.slug)
            self._repos[key] = gh_repo
        return gh_repo

    async def _deliver(self, repository: Repository, items: list[PolledItem]) -> int:
        fresh = [
            item
            for item in items
            if await self.store.record_delivery(
                item.delivery_id, item.event_type, repository.slug, None
            )
        ]
        # Several new commits become one push notification, like a real push.
        commits = [item for item in fresh if item.event_type == "push"]
        others = [item for item in fresh if item.event_type != "push"]
        deliveries: list[tuple[str, str, dict[str, Any]]] = []
        if commits:
            payload = dict(commits[-1].payload)
            payload["commits"] = [c for item in commits for c in item.payload["commits"]]
            deliveries.append((commits[-1].delivery_id, "push", payload))
        deliveries.extend((item.delivery_id, item.event_type, item.payload) for item in others)

        sent = 0
        for delivery_id, event_type, payload in deliveries:
            sent += await self.dispatcher.dispatch(
                WebhookDelivery(
                    delivery_id=delivery_id,
                    event_type=event_type,
                    repository=repository.full_name or repository.slug,
                    payload=payload,
                )
            )
        if deliveries:
            self.log.info(
                "github.poll_delivered repo={} events={} notifications={}",
                repository.slug,
                len(deliveries),
                sent,
            )
        return sent
