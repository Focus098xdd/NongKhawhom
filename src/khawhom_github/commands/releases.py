"""Release commands."""

from __future__ import annotations

from typing import Any

from core.permissions import PermissionLevel, has_level
from core.tools.embeds import info_embed
from discord import app_commands

from .formatting import fail, github_of, line_paginator, send_pages


@app_commands.command(name="releases", description="List recent releases")
@app_commands.describe(
    repository="Repository in owner/name format",
    limit="Number of releases (1-10)",
)
@has_level(PermissionLevel.MEMBER, module="github")
async def releases(
    interaction: Any,
    repository: str,
    limit: app_commands.Range[int, 1, 10] = 5,
) -> None:
    """List releases for a repository."""
    module = github_of(interaction)
    try:
        records = await module.services.releases.list(
            interaction.guild.id, repository, limit=limit
        )
    except Exception as exc:
        await fail(interaction, "Could not list releases", exc)
        return
    lines = [
        f"• `{release.tag_name}` — {release.name or 'untitled'}"
        for release in records
    ]
    await send_pages(interaction, line_paginator(lines, f"Releases · {repository}"))


def setup(bot: Any, group: Any) -> None:
    """Register release commands on a GitHub command group."""
    group.add_command(releases)
