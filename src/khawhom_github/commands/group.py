"""Registration of the ``/github`` application command group."""

from __future__ import annotations

from typing import Any

from discord import app_commands
from discord.ext import commands

from . import commits, issues, pull_requests, releases, repositories


class GithubGroup(
    app_commands.Group, name="github", description="GitHub integration commands"
):
    """Root group for every GitHub slash command."""


class GithubCog(commands.Cog):
    """Attach the GitHub command group to the shared bot."""

    def __init__(self, bot: Any) -> None:
        self.bot = bot
        self.group = GithubGroup()
        for module in (repositories, commits, pull_requests, issues, releases):
            module.setup(bot, self.group)
        bot.tree.add_command(self.group)

    async def cog_unload(self) -> None:
        """Remove the group when the extension is unloaded."""
        self.bot.tree.remove_command(self.group.name)


async def setup(bot: Any) -> None:
    """Load the GitHub command cog."""
    await bot.add_cog(GithubCog(bot))
