"""Pull request commands."""

from __future__ import annotations

from typing import Any

from core.permissions import PermissionLevel, has_level
from core.tools.embeds import info_embed
from discord import app_commands

from .formatting import fail, github_of, line_paginator, send_pages


@app_commands.command(name="prs", description="List pull requests")
@app_commands.describe(
    repository="Repository in owner/name format",
    state="open, closed, or all",
    limit="Number of pull requests (1-20)",
)
@has_level(PermissionLevel.MEMBER, module="github")
async def prs(
    interaction: Any,
    repository: str,
    state: str = "open",
    limit: app_commands.Range[int, 1, 20] = 10,
) -> None:
    """List pull requests for a repository."""
    module = github_of(interaction)
    try:
        records = await module.services.pull_requests.list(
            interaction.guild.id, repository, state=state, limit=limit
        )
    except Exception as exc:
        await fail(interaction, "Could not list pull requests", exc)
        return
    lines = [
        f"• `#{pr.number}` {pr.state} **{pr.author}** — {pr.title}"
        for pr in records
    ]
    await send_pages(interaction, line_paginator(lines, f"Pull requests · {repository}"))


@app_commands.command(name="pr", description="Display pull request details")
@app_commands.describe(
    repository="Repository in owner/name format",
    number="Pull request number",
)
@has_level(PermissionLevel.MEMBER, module="github")
async def pr(interaction: Any, repository: str, number: int) -> None:
    """Show details for one pull request."""
    module = github_of(interaction)
    try:
        detail = await module.services.pull_requests.get(
            interaction.guild.id, repository, number
        )
    except Exception as exc:
        await fail(interaction, "Could not load pull request", exc)
        return
    embed = info_embed(
        f"PR #{detail.number} · {detail.title}",
        f"**State:** {detail.state}\n"
        f"**Author:** {detail.author}\n"
        f"**Merged:** {detail.merged}\n"
        f"**Review:** {detail.review_state or 'none'}\n"
        f"**Checks:** {detail.check_state or 'none'}",
    )
    embed.url = detail.url
    await interaction.response.send_message(embed=embed)


def setup(bot: Any, group: Any) -> None:
    """Register pull request commands on a GitHub command group."""
    for command in (prs, pr):
        group.add_command(command)
