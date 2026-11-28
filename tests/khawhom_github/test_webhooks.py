"""Webhook signature, parsing, dispatch, and HTTP endpoint tests."""

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from khawhom_github.models.repository import (
    NotificationConfig,
    Repository,
    WebhookDelivery,
)
from khawhom_github.notifications import GitHubNotifier
from khawhom_github.webhooks import (
    InvalidWebhook,
    WebhookDispatcher,
    create_webhook_app,
    parse_event,
    verify_signature,
)
from khawhom_github.webhooks.handlers import handle_push, notification_kind


def signature(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_signature_verification(gh_settings):
    body = b'{"a":1}'
    good = signature(body, gh_settings.webhook_secret.get_secret_value())
    assert verify_signature(body, good, gh_settings.webhook_secret.get_secret_value())
    assert not verify_signature(body, "sha256=bad", "test-webhook-secret")
    assert not verify_signature(body, None, "test-webhook-secret")
    assert not verify_signature(body, good, "")


def test_parse_event_validates_headers_and_payload():
    payload = {
        "repository": {"full_name": "a/b"},
        "installation": {"id": 1},
    }
    event = parse_event(
        {"X-GitHub-Event": "push", "X-GitHub-Delivery": "d1"}, payload
    )
    assert event.event_type == "push"
    assert event.repository == "a/b"
    assert event.installation_id == 1

    with pytest.raises(InvalidWebhook):
        parse_event({"X-GitHub-Event": "push"}, payload)
    with pytest.raises(InvalidWebhook):
        parse_event({"X-GitHub-Event": "unknown", "X-GitHub-Delivery": "d2"}, payload)


async def test_push_handler_and_kind(store):
    repo = Repository(guild_id=100, installation_id=1, owner="a", name="b")
    delivery = WebhookDelivery(
        delivery_id="d1",
        event_type="push",
        repository="a/b",
        payload={
            "commits": [
                {
                    "author": {"name": "focus"},
                    "message": "Fix bug\nbody",
                    "url": "https://github.com/a/b/commit/1",
                }
            ]
        },
    )
    events = await handle_push(delivery, repo)
    assert len(events) == 1
    assert events[0].message == "focus: Fix bug"
    assert notification_kind("workflow_run", "Workflow: failure") == "error"


async def test_dispatcher_records_and_notifies(store, log):
    repo = Repository(guild_id=100, installation_id=1, owner="a", name="b")
    await store.add_repository(repo)
    await store.save_notification_config(
        NotificationConfig(guild_id=100, channel_id=55, enabled_events={"push"})
    )

    channel = type("Channel", (), {"send": _async_recorder()})()
    bot = type(
        "Bot",
        (),
        {"get_channel": lambda self, channel_id: channel if channel_id == 55 else None},
    )()
    notifier = GitHubNotifier(bot, store, log=log)
    dispatcher = WebhookDispatcher(store, notifier, log=log)

    delivery = WebhookDelivery(
        delivery_id="d1",
        event_type="push",
        repository="a/b",
        payload={"commits": [{"author": {"name": "focus"}, "message": "hi", "url": "u"}]},
    )
    assert await dispatcher.dispatch(delivery) == 1
    assert len(await store.list_events(100)) == 1
    assert channel.send.sent[0]["embed"].title == "a/b · push"


def _async_recorder():
    """Create an async callable that records its keyword arguments."""
    from unittest.mock import AsyncMock

    mock = AsyncMock()
    mock.sent = []

    async def record(**kwargs):
        mock.sent.append(kwargs)

    mock.side_effect = record
    return mock


async def test_default_channel_fallback(store, log):
    from types import SimpleNamespace

    await store.save_notification_config(NotificationConfig(guild_id=100))
    channel = type("Channel", (), {"send": _async_recorder()})()
    bot = SimpleNamespace(get_channel=lambda channel_id: channel if channel_id == 77 else None)
    settings = SimpleNamespace(default_channel_id=77)

    notifier = GitHubNotifier(bot, store, settings=settings, log=log)
    assert await notifier.notify(100, title="Hi", description="There", event_type="push")
    assert channel.send.sent[0]["embed"].title == "Hi"


async def test_receiver_verifies_deduplicates_and_accepts(gh_settings, store, log):
    repo = Repository(guild_id=100, installation_id=1, owner="a", name="b")
    await store.add_repository(repo)
    notifier = GitHubNotifier(object(), store, log=log)
    dispatcher = WebhookDispatcher(store, notifier, log=log)
    app = create_webhook_app(gh_settings, store, dispatcher, log=log)
    client = TestClient(app)

    assert client.get("/health").json() == {"status": "ok"}

    body = json.dumps(
        {
            "repository": {"full_name": "a/b"},
            "installation": {"id": 1},
            "commits": [{"author": {"name": "focus"}, "message": "hi", "url": "u"}],
        }
    ).encode()
    headers = {
        "X-GitHub-Event": "push",
        "X-GitHub-Delivery": "delivery-1",
        "X-Hub-Signature-256": signature(body, "test-webhook-secret"),
    }

    assert client.post(gh_settings.webhook_path, content=body, headers=headers).json() == {
        "status": "accepted"
    }
    assert client.post(gh_settings.webhook_path, content=body, headers=headers).json() == {
        "status": "duplicate"
    }
    bad_headers = dict(headers, **{"X-Hub-Signature-256": "sha256=bad"})
    assert client.post(gh_settings.webhook_path, content=body, headers=bad_headers).status_code == 401
