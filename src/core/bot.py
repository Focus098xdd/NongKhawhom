"""The shared Khawhom Discord bot instance."""

from __future__ import annotations

from typing import Any

import discord
from discord.ext import commands

from .config import ConfigurationError, Settings, get_settings
from .extensions import ExtensionManager
from .logger import get_logger
from .permissions.manager import PermissionManager
from .tools.notifications import NotificationService


def build_intents(settings: Settings) -> discord.Intents:
    """Create the gateway intents required by Core and its modules."""
    intents = discord.Intents.default()
    intents.message_content = settings.enable_message_content
    intents.members = True
    return intents


class KhawhomBot(commands.Bot):
    """Single bot instance shared by every Khawhom module."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        intents: discord.Intents | None = None,
        permissions: PermissionManager | None = None,
        modules: ExtensionManager | None = None,
        log: Any = None,
        **kwargs: Any,
    ) -> None:
        self.settings = settings if settings is not None else get_settings()
        self.log = log if log is not None else get_logger()
        self.permissions = (
            permissions
            if permissions is not None
            else PermissionManager(
                owner_ids=self.settings.owner_ids,
                developer_ids=self.settings.developer_ids,
                log=self.log,
            )
        )

        resolved_intents = intents if intents is not None else build_intents(self.settings)
        super().__init__(
            command_prefix=self.settings.command_prefix,
            intents=resolved_intents,
            description=kwargs.pop("description", "Khawhom, a modular Discord bot."),
            activity=kwargs.pop(
                "activity",
                discord.Activity(type=discord.ActivityType.listening, name="khawhom")
                if self.settings.activity_name is None
                else discord.Game(name=self.settings.activity_name),
            ),
            **kwargs,
        )

        self.modules = (
            modules
            if modules is not None
            else ExtensionManager(
                self,
                initial_extensions=self.settings.initial_extensions,
                log=self.log,
            )
        )
        self._notifications: NotificationService | None = None
        self.dashboard: Any | None = None

    @property
    def notifications(self) -> NotificationService:
        """Lazily created notification service."""
        if self._notifications is None:
            self._notifications = NotificationService(self, log=self.log)
        return self._notifications

    async def setup_hook(self) -> None:
        """Load modules, start the dashboard, and sync application commands."""
        await self.modules.load_all()
        await self.start_dashboard()
        await self.sync_commands()

    async def start_dashboard(self) -> None:
        """Start the web dashboard in the background when enabled."""
        if not self.settings.dashboard_enabled or self.dashboard is not None:
            return
        from dashboard import DashboardServer, create_dashboard_app

        app = create_dashboard_app(self, settings=self.settings, log=self.log)
        self.dashboard = DashboardServer(app, self.settings, log=self.log)
        await self.dashboard.start()

    async def sync_commands(self) -> None:
        """Sync the command tree globally or to configured guilds."""
        try:
            if self.settings.sync_guild_ids:
                for guild_id in self.settings.sync_guild_ids:
                    await self.tree.sync(guild=discord.Object(id=guild_id))
                    self.log.info("commands.synced guild={}", guild_id)
            else:
                await self.tree.sync()
                self.log.info("commands.synced scope=global")
        except discord.HTTPException as exc:
            self.log.error("commands.sync_failed error={}", exc)
        self.log.info(
            "commands.registered names={}",
            ", ".join(command.name for command in self.tree.get_commands()),
        )

    def run(self, *, token: str | None = None, reconnect: bool = True) -> None:
        """Start the bot using the configured token."""
        resolved = token if token is not None else self.settings.token
        if not resolved:
            raise ConfigurationError(
                "No Discord token configured. Set KHAWHOM_DISCORD_TOKEN or pass token=."
            )
        self.log.info("bot.starting")
        super().run(resolved, reconnect=reconnect)

    async def close(self) -> None:
        """Log, stop the dashboard, and perform the normal bot shutdown."""
        self.log.info("bot.shutting_down")
        if self.dashboard is not None:
            await self.dashboard.stop()
            self.dashboard = None
        await super().close()
