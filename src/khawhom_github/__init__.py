"""Khawhom GitHub integration module.

This package is a Core extension: ``async def setup(bot)`` initializes the
module and registers ``/github`` commands. It never creates a Discord client.
"""

from __future__ import annotations

from typing import Any

from core.logger import get_logger
from core.permissions import PermissionLevel

from .client import GitHubAppClient, GitHubClientError
from .config import GitHubSettings
from .notifications import GitHubNotifier
from .poller import GitHubPoller
from .services import GitHubServices, RepositoryError, RepositoryNotFound
from .storage import GitHubStore, MemoryStore, SqlAlchemyStore
from .webhooks import (
    InvalidWebhook,
    WebhookDispatcher,
    WebhookServer,
    create_webhook_app,
    parse_event,
    verify_signature,
)

__version__ = "0.1.0"


class GitHubModule:
    """Own all GitHub-specific state and services for one bot instance."""

    def __init__(
        self,
        bot: Any,
        *,
        settings: GitHubSettings | None = None,
        store: GitHubStore | None = None,
        client: GitHubAppClient | None = None,
        log: Any = None,
    ) -> None:
        self.bot = bot
        self.settings = settings if settings is not None else GitHubSettings()
        self.log = log if log is not None else (getattr(bot, "log", None) or get_logger())

        if store is not None:
            self.store = store
        elif self.settings.database_url:
            self.store = SqlAlchemyStore(self.settings.database_url)
        else:
            self.store = MemoryStore()

        self.client = client if client is not None else GitHubAppClient(
            self.settings, log=self.log
        )
        self.notifier = GitHubNotifier(
            bot, self.store, settings=self.settings, log=self.log
        )
        self.services = GitHubServices(
            self.client, self.store, self.settings, log=self.log
        )
        self.dispatcher = WebhookDispatcher(self.store, self.notifier, log=self.log)
        self.server: WebhookServer | None = None
        self.poller: GitHubPoller | None = None
        self._initialized = False

    async def initialize(self) -> None:
        """Prepare storage, seed installations, and start the webhook server."""
        if self._initialized:
            return
        await self.store.initialize()
        for installation_id, guild_id in self.settings.installation_guilds.items():
            await self.services.repositories.register_installation(
                installation_id, guild_id
            )

        permissions = getattr(self.bot, "permissions", None)
        if permissions is not None and hasattr(permissions, "set_module_permission"):
            permissions.set_module_permission("github", PermissionLevel.MEMBER)

        if self.settings.enabled and self.settings.has_webhook_secret:
            app = create_webhook_app(
                self.settings, self.store, self.dispatcher, log=self.log
            )
            self.server = WebhookServer(app, self.settings, log=self.log)
            await self.server.start()
        elif self.settings.use_polling:
            self.poller = GitHubPoller(
                self.client,
                self.store,
                self.dispatcher,
                interval=max(30, self.settings.poll_interval),
                log=self.log,
                wait_ready=getattr(self.bot, "wait_until_ready", None),
            )
            await self.poller.start()
        elif not self.settings.enabled:
            self.log.warning(
                "github.notifications_disabled reason=GITHUB_ENABLED is not true"
            )
        else:
            self.log.warning(
                "github.notifications_disabled reason=no webhook secret, no credentials "
                "for polling, or GITHUB_POLL_INTERVAL=0"
            )

        self._initialized = True
        self.log.info(
            "github.initialized auth={} database={}",
            self.settings.auth_mode,
            self.settings.database_url or "memory",
        )

    async def close(self) -> None:
        """Release webhook, API, and database resources."""
        if self.server is not None:
            await self.server.stop()
        if self.poller is not None:
            await self.poller.stop()
        await self.client.close()
        if isinstance(self.store, SqlAlchemyStore):
            await self.store.close()


async def setup(bot: Any) -> None:
    """Core extension entry point."""
    bot.github = GitHubModule(bot)
    await bot.github.initialize()
    await bot.load_extension("khawhom_github.commands")


__all__ = [
    "GitHubModule",
    "GitHubSettings",
    "GitHubAppClient",
    "GitHubClientError",
    "GitHubNotifier",
    "GitHubPoller",
    "GitHubServices",
    "RepositoryError",
    "RepositoryNotFound",
    "GitHubStore",
    "MemoryStore",
    "SqlAlchemyStore",
    "WebhookDispatcher",
    "WebhookServer",
    "InvalidWebhook",
    "create_webhook_app",
    "parse_event",
    "verify_signature",
    "__version__",
]
