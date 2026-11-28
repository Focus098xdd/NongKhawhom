"""Gateway events related to guild members."""

from __future__ import annotations

from typing import Any

from discord.ext import commands


class MemberEvents(commands.Cog):
    """Log member join and leave events."""

    def __init__(self, bot: Any) -> None:
        self.bot = bot
        self.log = bot.log

    @commands.Cog.listener()
    async def on_member_join(self, member: Any) -> None:
        """Report a new member in a guild."""
        self.log.info(
            "member.join guild={} id={}",
            getattr(getattr(member, "guild", None), "id", None),
            member.id,
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: Any) -> None:
        """Report a member leaving a guild."""
        self.log.info(
            "member.remove guild={} id={}",
            getattr(getattr(member, "guild", None), "id", None),
            member.id,
        )


async def setup(bot: Any) -> None:
    """Load the member event cog."""
    await bot.add_cog(MemberEvents(bot))
