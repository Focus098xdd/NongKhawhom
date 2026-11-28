"""Commit history commands."""

from __future__ import annotations

from typing import Any

from core.permissions import PermissionLevel, has_level
from discord import app_commands

from .formatting import fail, github_of, line_paginator, send_pages


@app_commands.command(name="commits", description="Show recent commits")
@app_commands.describe(
    repository="Repository in owner/name format",
    branch="Branch or ref (defaults to the repository default)",
    limit="Number of commits (1-20)",
)
@has_level(PermissionLevel.MEMBER, module="github")
async def commits(
    interaction: Any,
    repository: str,
    branch: str | None = None,
    limit: app_commands.Range[int, 1, 20] = 5,
) -> None:
    """Display the latest commits for a repository."""
    module = github_of(interaction)
    try:
        records = await module.services.repositories.commits(
            interaction.guild.id, repository, branch=branch, limit=limit
        )
    except Exception as exc:
        await fail(interaction, "Could not load commits", exc)
        return
    lines = [
        f"• `{commit.sha}` **{commit.author}** — {commit.message}"
        for commit in records
    ]
    await send_pages(interaction, line_paginator(lines, f"Commits · {repository}"))


def setup(bot: Any, group: Any) -> None:
    """Register commit commands on a GitHub command group."""
    group.add_command(commits)
