"""GitHub webhook event parsing and validation."""

from __future__ import annotations

from typing import Any, Mapping

from pydantic import ValidationError

from ..models.repository import DEFAULT_EVENTS, WebhookDelivery

SUPPORTED_EVENTS = DEFAULT_EVENTS | {"ping"}


class InvalidWebhook(ValueError):
    """Raised when a delivery cannot be parsed or is unsupported."""


def parse_event(headers: Mapping[str, str], payload: Any) -> WebhookDelivery:
    """Build a :class:`WebhookDelivery` from webhook headers and JSON body."""
    folded = {key.lower(): value for key, value in headers.items()}
    event_type = folded.get("x-github-event")
    delivery_id = folded.get("x-github-delivery")

    if not event_type or not delivery_id:
        raise InvalidWebhook("Missing X-GitHub-Event or X-GitHub-Delivery header.")
    if event_type not in SUPPORTED_EVENTS:
        raise InvalidWebhook(f"Unsupported event type: {event_type}")
    if not isinstance(payload, dict):
        raise InvalidWebhook("Webhook payload must be a JSON object.")

    repository = None
    repo_payload = payload.get("repository")
    if isinstance(repo_payload, dict):
        repository = repo_payload.get("full_name")

    installation_id = None
    installation = payload.get("installation")
    if isinstance(installation, dict):
        raw_id = installation.get("id")
        if isinstance(raw_id, int):
            installation_id = raw_id

    try:
        return WebhookDelivery(
            delivery_id=delivery_id,
            event_type=event_type,
            installation_id=installation_id,
            repository=repository,
            payload=payload,
        )
    except ValidationError as exc:
        raise InvalidWebhook(str(exc)) from exc
