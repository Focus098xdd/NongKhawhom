"""Handlers that convert GitHub webhook payloads into Discord notifications."""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from core.logger import get_logger

from ..models.repository import ActivityEvent, Repository, WebhookDelivery
from ..notifications import GitHubNotifier
from ..storage import GitHubStore

Handler = Callable[[WebhookDelivery, Repository], Awaitable[list[ActivityEvent]]]


def _first_line(text: Any) -> str:
    return (str(text or "")).splitlines()[0] if text else ""


async def handle_ping(delivery: WebhookDelivery, repository: Repository) -> list[ActivityEvent]:
    """Ignore GitHub's ping event."""
    return []


async def handle_push(delivery: WebhookDelivery, repository: Repository) -> list[ActivityEvent]:
    """Notify about pushed commits."""
    payload = delivery.payload
    commits = payload.get("commits") or []
    events: list[ActivityEvent] = []
    for commit in commits[:10]:
        if not isinstance(commit, dict):
            continue
        author = (commit.get("author") or {}).get("name", "unknown")
        events.append(
            ActivityEvent(
                guild_id=repository.guild_id,
                repository=repository.slug,
                event_type="push",
                message=f"{author}: {_first_line(commit.get('message'))}",
                url=commit.get("url", ""),
            )
        )
    if not events:
        pusher = (payload.get("pusher") or {}).get("name", "someone")
        events.append(
            ActivityEvent(
                guild_id=repository.guild_id,
                repository=repository.slug,
                event_type="push",
                message=f"{pusher} pushed to {payload.get('ref', 'a branch')}",
                url=payload.get("compare", ""),
            )
        )
    return events


async def handle_pull_request(
    delivery: WebhookDelivery, repository: Repository
) -> list[ActivityEvent]:
    """Notify about pull request changes."""
    payload = delivery.payload
    pull = payload.get("pull_request") or {}
    action = payload.get("action", "updated")
    number = pull.get("number", "?")
    author = (pull.get("user") or {}).get("login", "unknown")
    return [
        ActivityEvent(
            guild_id=repository.guild_id,
            repository=repository.slug,
            event_type="pull_request",
            message=f"PR #{number} {action} by {author}: {_first_line(pull.get('title'))}",
            url=pull.get("html_url", ""),
        )
    ]


async def handle_issues(delivery: WebhookDelivery, repository: Repository) -> list[ActivityEvent]:
    """Notify about issue changes."""
    payload = delivery.payload
    issue = payload.get("issue") or {}
    action = payload.get("action", "updated")
    number = issue.get("number", "?")
    author = (issue.get("user") or {}).get("login", "unknown")
    return [
        ActivityEvent(
            guild_id=repository.guild_id,
            repository=repository.slug,
            event_type="issues",
            message=f"Issue #{number} {action} by {author}: {_first_line(issue.get('title'))}",
            url=issue.get("html_url", ""),
        )
    ]


async def handle_release(delivery: WebhookDelivery, repository: Repository) -> list[ActivityEvent]:
    """Notify about released versions."""
    payload = delivery.payload
    release = payload.get("release") or {}
    tag = release.get("tag_name", "unknown")
    return [
        ActivityEvent(
            guild_id=repository.guild_id,
            repository=repository.slug,
            event_type="release",
            message=f"Released {tag}: {_first_line(release.get('name') or release.get('body'))}",
            url=release.get("html_url", ""),
        )
    ]


async def handle_workflow_run(
    delivery: WebhookDelivery, repository: Repository
) -> list[ActivityEvent]:
    """Notify about GitHub Actions workflow results."""
    run = delivery.payload.get("workflow_run") or {}
    name = run.get("name", "Workflow")
    conclusion = run.get("conclusion") or run.get("status", "running")
    return [
        ActivityEvent(
            guild_id=repository.guild_id,
            repository=repository.slug,
            event_type="workflow_run",
            message=f"{name}: {conclusion}",
            url=run.get("html_url", ""),
        )
    ]


async def handle_deployment_status(
    delivery: WebhookDelivery, repository: Repository
) -> list[ActivityEvent]:
    """Notify about deployment status changes."""
    status = delivery.payload.get("deployment_status") or {}
    state = status.get("state", "unknown")
    return [
        ActivityEvent(
            guild_id=repository.guild_id,
            repository=repository.slug,
            event_type="deployment_status",
            message=f"Deployment {state}",
            url=status.get("target_url", ""),
        )
    ]


HANDLERS: dict[str, Handler] = {
    "ping": handle_ping,
    "push": handle_push,
    "pull_request": handle_pull_request,
    "issues": handle_issues,
    "release": handle_release,
    "workflow_run": handle_workflow_run,
    "deployment_status": handle_deployment_status,
}


def notification_kind(event_type: str, message: str) -> str:
    """Choose an embed colour for an event."""
    if event_type in {"release", "deployment_status"} or "success" in message:
        return "success"
    if event_type == "workflow_run" and "failure" in message:
        return "error"
    if event_type == "issues" and " closed" in message:
        return "success"
    return "info"


class WebhookDispatcher:
    """Route a validated delivery to matching guild repositories."""

    def __init__(
        self,
        store: GitHubStore,
        notifier: GitHubNotifier,
        *,
        log: Any = None,
        handlers: dict[str, Handler] | None = None,
    ) -> None:
        self.store = store
        self.notifier = notifier
        self.log = log if log is not None else get_logger()
        self.handlers = handlers if handlers is not None else HANDLERS

    async def dispatch(self, delivery: WebhookDelivery) -> int:
        """Process a delivery for every guild connected to its repository."""
        handler = self.handlers.get(delivery.event_type)
        if handler is None:
            return 0

        repositories = await self.store.all_repositories()
        matches = [
            repo
            for repo in repositories
            if delivery.repository in (repo.slug, repo.full_name, None)
        ]
        processed = 0
        for repository in matches:
            events = await handler(delivery, repository)
            for event in events:
                await self.store.record_event(event)
                await self.notifier.notify(
                    event.guild_id,
                    title=f"{repository.slug} · {event.event_type}",
                    description=event.message,
                    event_type=event.event_type,
                    url=event.url,
                    kind=notification_kind(event.event_type, event.message),
                )
                processed += 1
        self.log.debug(
            "github.webhook_dispatched id={} type={} repositories={}",
            delivery.delivery_id,
            delivery.event_type,
            len(matches),
        )
        return processed
