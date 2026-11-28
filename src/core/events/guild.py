"""Gateway events related to guilds."""

from __future__ import annotations

from typing import Any

from discord.ext import commands


class GuildEvents(commands.Cog):
    """Log guild lifecycle events emitted by the Discord gateway."""

    def __init__(self, bot: Any) -> None:
        self.bot = bot
        self.log = bot.log

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        """Report that the bot has connected to Discord."""
        user = getattr(self.bot, "user", None)
        self.log.info(
            "bot.ready user={} guilds={}",
            getattr(user, "name", "unknown"),
            len(getattr(self.bot, "guilds", ())),
        )

    @commands.Cog.listener()
    async def on_guild_join(self, guild: Any) -> None:
        """Report that the bot joined a guild."""
        self.log.info("guild.join id={} name={}", guild.id, guild.name)

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: Any) -> None:
        """Report that the bot left a guild."""
        self.log.info("guild.remove id={} name={}", guild.id, guild.name)

    @commands.Cog.listener()
    async def on_guild_update(self, before: Any, after: Any) -> None:
        """Report guild setting changes."""
        if getattr(before, "name", None) != getattr(after, "name", None):
            self.log.info(
                "guild.rename id={} old={} new={}",
                after.id,
                before.name,
                after.name,
            )


async def setup(bot: Any) -> None:
    """Load the guild event cog."""
    await bot.add_cog(GuildEvents(bot))
