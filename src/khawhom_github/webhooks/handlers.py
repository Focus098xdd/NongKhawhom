"""Handlers that convert GitHub webhook payloads into Discord notifications."""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from core.logger import get_logger

from ..models.repository import ActivityEvent, Repository, WebhookDelivery
from ..notifications import GitHubNotifier
from ..storage import GitHubStore

Handler = Callable[[WebhookDelivery, Repository], Awaitable[list[ActivityEvent]]]

MAX_PUSH_COMMITS = 10

# Only these actions produce a notification; the rest (labeled, assigned,
# synchronize, edited, ...) are noise and are ignored.
PULL_REQUEST_ACTIONS = frozenset({"opened", "closed", "reopened", "ready_for_review"})
ISSUE_ACTIONS = frozenset({"opened", "closed", "reopened"})
RELEASE_ACTIONS = frozenset({"published"})
DEPLOYMENT_STATES = frozenset({"success", "failure", "error"})
FAILURE_WORDS = ("failure", "error", "timed_out", "startup_failure")


def _first_line(text: Any) -> str:
    return (str(text or "")).splitlines()[0] if text else ""


def _event(repository: Repository, event_type: str, message: str, url: Any) -> ActivityEvent:
    return ActivityEvent(
        guild_id=repository.guild_id,
        repository=repository.slug,
        event_type=event_type,
        message=message,
        url=str(url or ""),
    )


async def handle_ping(delivery: WebhookDelivery, repository: Repository) -> list[ActivityEvent]:
    """Ignore GitHub's ping event."""
    return []


async def handle_push(delivery: WebhookDelivery, repository: Repository) -> list[ActivityEvent]:
    """Summarize one push as a single notification."""
    payload = delivery.payload
    if payload.get("deleted"):
        return []

    ref = str(payload.get("ref") or "")
    branch = ref.removeprefix("refs/heads/").removeprefix("refs/tags/") or "a branch"
    pusher = (payload.get("pusher") or {}).get("name") or (
        (payload.get("sender") or {}).get("login") or "someone"
    )
    commits = [commit for commit in payload.get("commits") or [] if isinstance(commit, dict)]

    if not commits:
        return [_event(repository, "push", f"{pusher} pushed to {branch}", payload.get("compare"))]

    if len(commits) == 1:
        commit = commits[0]
        author = (commit.get("author") or {}).get("name", pusher)
        return [
            _event(
                repository,
                "push",
                f"{author}: {_first_line(commit.get('message'))}",
                commit.get("url"),
            )
        ]

    lines = [f"{pusher} pushed {len(commits)} commits to {branch}"]
    for commit in commits[:MAX_PUSH_COMMITS]:
        sha = str(commit.get("id") or "")[:7]
        author = (commit.get("author") or {}).get("name", "unknown")
        lines.append(f"`{sha}` {_first_line(commit.get('message'))} - {author}")
    if len(commits) > MAX_PUSH_COMMITS:
        lines.append(f"...and {len(commits) - MAX_PUSH_COMMITS} more")
    return [_event(repository, "push", "\n".join(lines), payload.get("compare"))]


async def handle_pull_request(
    delivery: WebhookDelivery, repository: Repository
) -> list[ActivityEvent]:
    """Notify about meaningful pull request changes."""
    payload = delivery.payload
    action = payload.get("action")
    if action not in PULL_REQUEST_ACTIONS:
        return []
    pull = payload.get("pull_request") or {}
    if action == "closed" and pull.get("merged"):
        action = "merged"
    number = pull.get("number", "?")
    author = (pull.get("user") or {}).get("login", "unknown")
    return [
        _event(
            repository,
            "pull_request",
            f"PR #{number} {action} by {author}: {_first_line(pull.get('title'))}",
            pull.get("html_url"),
        )
    ]


async def handle_issues(delivery: WebhookDelivery, repository: Repository) -> list[ActivityEvent]:
    """Notify about issues being opened, closed, or reopened."""
    payload = delivery.payload
    action = payload.get("action")
    if action not in ISSUE_ACTIONS:
        return []
    issue = payload.get("issue") or {}
    number = issue.get("number", "?")
    author = (issue.get("user") or {}).get("login", "unknown")
    return [
        _event(
            repository,
            "issues",
            f"Issue #{number} {action} by {author}: {_first_line(issue.get('title'))}",
            issue.get("html_url"),
        )
    ]


async def handle_release(delivery: WebhookDelivery, repository: Repository) -> list[ActivityEvent]:
    """Notify once when a release is published."""
    payload = delivery.payload
    if payload.get("action") not in RELEASE_ACTIONS:
        return []
    release = payload.get("release") or {}
    tag = release.get("tag_name", "unknown")
    return [
        _event(
            repository,
            "release",
            f"Released {tag}: {_first_line(release.get('name') or release.get('body'))}",
            release.get("html_url"),
        )
    ]


async def handle_workflow_run(
    delivery: WebhookDelivery, repository: Repository
) -> list[ActivityEvent]:
    """Notify about finished GitHub Actions workflow runs."""
    payload = delivery.payload
    if payload.get("action") != "completed":
        return []
    run = payload.get("workflow_run") or {}
    name = run.get("name", "Workflow")
    conclusion = run.get("conclusion") or "completed"
    branch = run.get("head_branch")
    suffix = f" on {branch}" if branch else ""
    return [
        _event(repository, "workflow_run", f"{name}{suffix}: {conclusion}", run.get("html_url"))
    ]


async def handle_deployment_status(
    delivery: WebhookDelivery, repository: Repository
) -> list[ActivityEvent]:
    """Notify about finished deployments."""
    payload = delivery.payload
    status = payload.get("deployment_status") or {}
    state = status.get("state", "unknown")
    if state not in DEPLOYMENT_STATES:
        return []
    environment = (payload.get("deployment") or {}).get("environment") or status.get(
        "environment"
    )
    target = f" to {environment}" if environment else ""
    return [
        _event(
            repository,
            "deployment_status",
            f"Deployment{target}: {state}",
            status.get("target_url") or status.get("environment_url"),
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
    if event_type in {"workflow_run", "deployment_status"}:
        status = message.rsplit(":", 1)[-1].strip().lower()
        if status in FAILURE_WORDS:
            return "error"
        if status == "success":
            return "success"
        return "warning" if status == "cancelled" else "info"
    if event_type == "release":
        return "success"
    if event_type == "pull_request" and " merged by " in message:
        return "success"
    if event_type == "issues" and " closed by " in message:
        return "success"
    return "info"


def _matches(delivery_repository: str | None, repository: Repository) -> bool:
    """GitHub repository names are case-insensitive."""
    if not delivery_repository:
        return False
    target = delivery_repository.lower()
    return target in {repository.slug.lower(), (repository.full_name or "").lower()}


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
        matches = [repo for repo in repositories if _matches(delivery.repository, repo)]
        if not matches and delivery.event_type != "ping":
            self.log.warning(
                "github.webhook_unmatched id={} type={} repository={} "
                "(connect it with /github connect first)",
                delivery.delivery_id,
                delivery.event_type,
                delivery.repository,
            )

        processed = 0
        for repository in matches:
            try:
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
            except Exception as exc:  # one guild must not break the others
                self.log.exception(
                    "github.webhook_dispatch_failed id={} guild={} repository={} error={}",
                    delivery.delivery_id,
                    repository.guild_id,
                    repository.slug,
                    exc,
                )
        self.log.debug(
            "github.webhook_dispatched id={} type={} repositories={} notifications={}",
            delivery.delivery_id,
            delivery.event_type,
            len(matches),
            processed,
        )
        return processed
