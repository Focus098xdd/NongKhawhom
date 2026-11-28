"""Centralized notification delivery for all KhawHom modules."""

from __future__ import annotations

from typing import Any

import discord

from .embeds import base_embed

DELIVERY_ERRORS = (discord.DiscordException, AttributeError)


class NotificationService:
    """Send consistently formatted embeds to users or channels."""

    def __init__(self, bot: Any, *, log: Any = None) -> None:
        self.bot = bot
        self.log = log if log is not None else getattr(bot, "log", None)

    def _embed(self, title: str, message: str, kind: str) -> discord.Embed:
        return base_embed(title, message, kind=kind)

    async def send_to_user(
        self, user_id: int, *, title: str, message: str, kind: str = "info"
    ) -> bool:
        """DM a user by ID. Return ``False`` if delivery fails."""
        try:
            user = self.bot.get_user(user_id) or await self.bot.fetch_user(user_id)
            await user.send(embed=self._embed(title, message, kind))
            return True
        except DELIVERY_ERRORS as exc:
            self._log_failure("user", user_id, exc)
            return False

    async def send_to_channel(
        self, channel_id: int, *, title: str, message: str, kind: str = "info"
    ) -> bool:
        """Send a message to a channel by ID. Return ``False`` if delivery fails."""
        try:
            channel = self.bot.get_channel(channel_id) or await self.bot.fetch_channel(channel_id)
            await channel.send(embed=self._embed(title, message, kind))
            return True
        except DELIVERY_ERRORS as exc:
            self._log_failure("channel", channel_id, exc)
            return False

    def _log_failure(self, target: str, target_id: int, exc: BaseException) -> None:
        if self.log is not None:
            self.log.warning(
                "notification.failed target={} id={} error={}",
                target,
                target_id,
                exc,
            )
