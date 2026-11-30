"""FastAPI webhook receiver with HMAC signature verification."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
from typing import Any
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request

from core.logger import get_logger

from ..config import GitHubSettings
from ..models.repository import WebhookDelivery
from ..storage import GitHubStore
from .events import SUPPORTED_EVENTS, InvalidWebhook, parse_event
from .handlers import WebhookDispatcher


def _decode_payload(body: bytes, content_type: str) -> Any:
    """Decode JSON or GitHub's ``application/x-www-form-urlencoded`` delivery."""
    if "application/x-www-form-urlencoded" in content_type.lower():
        fields = parse_qs(body.decode("utf-8"))
        if "payload" not in fields:
            raise InvalidWebhook("Form-encoded delivery is missing the payload field.")
        return json.loads(fields["payload"][0])
    return json.loads(body)


def verify_signature(body: bytes, header: str | None, secret: str) -> bool:
    """Verify GitHub's ``X-Hub-Signature-256`` using constant-time compare."""
    if not header or not header.startswith("sha256=") or not secret:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


def create_webhook_app(
    settings: GitHubSettings,
    store: GitHubStore,
    dispatcher: WebhookDispatcher,
    *,
    log: Any = None,
) -> FastAPI:
    """Build the FastAPI application that receives GitHub deliveries."""
    logger = log if log is not None else get_logger()
    app = FastAPI(title="KhawHom GitHub Webhooks")
    # Keep strong references so pending dispatches aren't garbage-collected.
    background: set[asyncio.Task] = set()

    def _finish(task: asyncio.Task, delivery_id: str) -> None:
        background.discard(task)
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            logger.error("github.webhook_dispatch_crashed id={} error={!r}", delivery_id, exc)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post(settings.webhook_path)
    async def receive(request: Request) -> dict[str, str]:
        body = await request.body()
        signature = request.headers.get("X-Hub-Signature-256")
        if not verify_signature(body, signature, settings.webhook_secret.get_secret_value()):
            raise HTTPException(status_code=401, detail="Invalid webhook signature.")

        event_type = request.headers.get("X-GitHub-Event", "")
        if event_type and event_type not in SUPPORTED_EVENTS:
            # Acknowledge so GitHub doesn't mark the delivery as failed.
            logger.debug("github.webhook_ignored type={}", event_type)
            return {"status": "ignored"}
        try:
            payload = _decode_payload(body, request.headers.get("content-type", ""))
            delivery: WebhookDelivery = parse_event(request.headers, payload)
        except InvalidWebhook as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Malformed webhook payload.") from exc

        fresh = await store.record_delivery(
            delivery.delivery_id,
            event_type,
            delivery.repository,
            delivery.installation_id,
        )
        if not fresh:
            logger.debug("github.webhook_duplicate id={}", delivery.delivery_id)
            return {"status": "duplicate"}

        task = asyncio.create_task(dispatcher.dispatch(delivery))
        background.add(task)
        task.add_done_callback(lambda done: _finish(done, delivery.delivery_id))
        logger.info(
            "github.webhook_accepted id={} type={}", delivery.delivery_id, event_type
        )
        return {"status": "accepted"}

    return app


class WebhookServer:
    """Run the webhook app as a background uvicorn server."""

    def __init__(self, app: FastAPI, settings: GitHubSettings, *, log: Any = None) -> None:
        self.app = app
        self.settings = settings
        self.log = log if log is not None else get_logger()
        self._server: Any = None
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        """Start serving in the background."""
        if self._task is not None:
            return
        import uvicorn

        config = uvicorn.Config(
            self.app,
            host=self.settings.webhook_host,
            port=self.settings.webhook_port,
            log_level="warning",
            access_log=False,
        )
        self._server = uvicorn.Server(config)
        self._task = asyncio.create_task(self._server.serve())
        self.log.info(
            "github.webhook_server_started host={} port={} path={}",
            self.settings.webhook_host,
            self.settings.webhook_port,
            self.settings.webhook_path,
        )

    async def stop(self) -> None:
        """Stop the background server."""
        if self._server is not None:
            self._server.should_exit = True
        if self._task is not None:
            await self._task
            self._task = None
        self.log.info("github.webhook_server_stopped")
