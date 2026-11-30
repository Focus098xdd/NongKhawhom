"""GitHub notification delivery using Core's embed utilities."""

from __future__ import annotations

from typing import Any

import discord

from core.logger import get_logger
from core.tools.embeds import base_embed

from .models.repository import DEFAULT_EVENTS, NotificationConfig
from .storage import GitHubStore

DELIVERY_ERRORS = (discord.DiscordException, AttributeError)


class GitHubNotifier:
    """Send GitHub event notifications to configured Discord channels."""

    def __init__(self, bot: Any, store: GitHubStore, *, settings: Any = None, log: Any = None) -> None:
        self.bot = bot
        self.store = store
        self.settings = settings
        self.log = log if log is not None else get_logger()

    async def notify(
        self,
        guild_id: int,
        *,
        title: str,
        description: str,
        event_type: str,
        url: str = "",
        kind: str = "info",
        fields: list[tuple[str, str]] | None = None,
    ) -> bool:
        """Send one notification if the guild enables its event type."""
        config = await self.store.get_notification_config(guild_id)
        channel_id = config.channel_id
        if channel_id is None and self.settings is not None:
            channel_id = self.settings.default_channel_id
        if not config.allows(event_type):
            return False
        if channel_id is None:
            self.log.warning(
                "github.notification_skipped guild={} reason=no channel "
                "(use /github config or GITHUB_DEFAULT_CHANNEL_ID)",
                guild_id,
            )
            return False

        embed = base_embed(title[:256], description[:4096], kind=kind)
        if url:
            embed.url = url
        for name, value in fields or ():
            embed.add_field(name=name, value=value[:1024], inline=False)

        content = self._mentions(config)
        try:
            channel = self.bot.get_channel(channel_id)
            if channel is None:
                channel = await self.bot.fetch_channel(channel_id)
            await channel.send(content=content or None, embed=embed)
            return True
        except DELIVERY_ERRORS as exc:
            self.log.warning(
                "github.notification_failed guild={} channel={} error={}",
                guild_id,
                channel_id,
                exc,
            )
            return False

    @staticmethod
    def _mentions(config: NotificationConfig) -> str:
        parts: list[str] = []
        if config.mention_role_id is not None:
            parts.append(f"<@&{config.mention_role_id}>")
        parts.extend(f"<@{user_id}>" for user_id in sorted(config.mention_user_ids))
        return " ".join(parts)

    async def configure(
        self,
        guild_id: int,
        *,
        channel_id: int | None = None,
        enabled_events: set[str] | None = None,
        mention_role_id: int | None = None,
        mention_user_ids: set[int] | None = None,
        format: str | None = None,
    ) -> NotificationConfig:
        """Update and persist a guild's notification preferences."""
        config = await self.store.get_notification_config(guild_id)
        if channel_id is not None:
            config.channel_id = channel_id
        if enabled_events is not None:
            config.enabled_events = set(enabled_events) & set(DEFAULT_EVENTS)
        if mention_role_id is not None:
            config.mention_role_id = mention_role_id
        if mention_user_ids is not None:
            config.mention_user_ids = set(mention_user_ids)
        if format is not None:
            config.format = format
        await self.store.save_notification_config(config)
        return config
