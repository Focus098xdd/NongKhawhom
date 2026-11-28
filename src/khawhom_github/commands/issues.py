"""Issue commands."""

from __future__ import annotations

from typing import Any

from core.permissions import PermissionLevel, has_level
from core.tools.embeds import info_embed
from discord import app_commands

from .formatting import fail, github_of, line_paginator, send_pages


@app_commands.command(name="issues", description="List repository issues")
@app_commands.describe(
    repository="Repository in owner/name format",
    state="open, closed, or all",
    limit="Number of issues (1-20)",
)
@has_level(PermissionLevel.MEMBER, module="github")
async def issues(
    interaction: Any,
    repository: str,
    state: str = "open",
    limit: app_commands.Range[int, 1, 20] = 10,
) -> None:
    """List issues for a repository."""
    module = github_of(interaction)
    try:
        records = await module.services.issues.list(
            interaction.guild.id, repository, state=state, limit=limit
        )
    except Exception as exc:
        await fail(interaction, "Could not list issues", exc)
        return
    lines = [
        f"• `#{issue.number}` {issue.state} **{issue.author}** — {issue.title}"
        for issue in records
    ]
    await send_pages(interaction, line_paginator(lines, f"Issues · {repository}"))


@app_commands.command(name="issue", description="Display issue details")
@app_commands.describe(
    repository="Repository in owner/name format",
    number="Issue number",
)
@has_level(PermissionLevel.MEMBER, module="github")
async def issue(interaction: Any, repository: str, number: int) -> None:
    """Show details for one issue."""
    module = github_of(interaction)
    try:
        detail = await module.services.issues.get(interaction.guild.id, repository, number)
    except Exception as exc:
        await fail(interaction, "Could not load issue", exc)
        return
    embed = info_embed(
        f"Issue #{detail.number} · {detail.title}",
        f"**State:** {detail.state}\n"
        f"**Author:** {detail.author}\n"
        f"**Labels:** {', '.join(detail.labels) or 'none'}\n"
        f"**Assignees:** {', '.join(detail.assignees) or 'none'}",
    )
    embed.url = detail.url
    await interaction.response.send_message(embed=embed)


def setup(bot: Any, group: Any) -> None:
    """Register issue commands on a GitHub command group."""
    for command in (issues, issue):
        group.add_command(command)
