"""Help command and command-discovery helpers."""

from __future__ import annotations

from typing import Any

from discord import app_commands
from discord.ext import commands

from ..tools.pagination import Paginator, PaginatorView

PAGE_SIZE = 8


def command_lines(bot: Any) -> list[str]:
    """Return a flattened, sorted list of command descriptions."""
    lines: list[str] = []
    for command in sorted(bot.tree.get_commands(), key=lambda item: item.name):
        subcommands = getattr(command, "commands", None)
        if subcommands:
            lines.append(f"`/{command.name}` — {command.description}")
            for subcommand in sorted(subcommands, key=lambda item: item.name):
                lines.append(
                    f"　`/{command.name} {subcommand.name}` — {subcommand.description}"
                )
        else:
            lines.append(f"`/{command.name}` — {command.description}")
    return lines


def build_help_pages(bot: Any, *, page_size: int = PAGE_SIZE) -> list[str]:
    """Chunk the command list into page-sized strings."""
    lines = command_lines(bot) or ["No commands are registered."]
    return [
        "\n".join(lines[index : index + page_size])
        for index in range(0, len(lines), page_size)
    ]


class HelpCog(commands.Cog):
    """Provide a top-level ``/help`` alias for command discovery."""

    def __init__(self, bot: Any) -> None:
        self.bot = bot

    @app_commands.command(name="help", description="List all Khawhom commands")
    async def help(self, interaction: Any) -> None:
        """Show the command list in a paginated view."""
        paginator = Paginator(build_help_pages(self.bot), title="Khawhom commands")
        view = PaginatorView(paginator, owner_id=interaction.user.id)
        await view.send(interaction)


async def setup(bot: Any) -> None:
    """Load the help cog."""
    await bot.add_cog(HelpCog(bot))
