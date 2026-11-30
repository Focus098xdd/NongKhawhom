"""Repository connection and configuration commands."""

from __future__ import annotations

from typing import Any

from core.permissions import PermissionLevel, has_level
from core.tools.embeds import info_embed, success_embed
from discord import Role, app_commands
from discord.abc import GuildChannel

from ..models.repository import DEFAULT_EVENTS
from .formatting import fail, github_of, line_paginator, send_pages


@app_commands.command(name="connect", description="Connect a GitHub repository")
@app_commands.describe(
    repository="Repository in owner/name format",
    installation_id="GitHub App installation ID (optional)",
)
@has_level(PermissionLevel.MODERATOR, module="github")
async def connect(
    interaction: Any, repository: str, installation_id: int | None = None
) -> None:
    """Connect a repository to this server."""
    module = github_of(interaction)
    try:
        owner, name = repository.split("/", 1)
    except ValueError:
        await fail(interaction, "Invalid repository", ValueError("Use owner/name format."))
        return
    try:
        record = await module.services.repositories.connect(
            interaction.guild.id, owner, name, installation_id
        )
    except Exception as exc:
        await fail(interaction, "Could not connect repository", exc)
        return
    await interaction.response.send_message(
        embed=success_embed("Repository connected", record.slug), ephemeral=True
    )


@app_commands.command(name="disconnect", description="Disconnect a GitHub repository")
@app_commands.describe(repository="Repository in owner/name format")
@has_level(PermissionLevel.MODERATOR, module="github")
async def disconnect(interaction: Any, repository: str) -> None:
    """Disconnect a repository from this server."""
    module = github_of(interaction)
    removed = await module.services.repositories.disconnect(interaction.guild.id, repository)
    if not removed:
        await fail(interaction, "Not connected", LookupError(f"`{repository}` is not connected."))
        return
    await interaction.response.send_message(
        embed=success_embed("Repository disconnected", repository), ephemeral=True
    )


@app_commands.command(name="repos", description="List connected repositories")
@has_level(PermissionLevel.MEMBER, module="github")
async def repos(interaction: Any) -> None:
    """List repositories connected to this server."""
    module = github_of(interaction)
    records = await module.services.repositories.list(interaction.guild.id)
    lines = [
        f"• `{repo.slug}` — installation `{repo.installation_id}`"
        for repo in records
    ]
    await send_pages(interaction, line_paginator(lines, "Connected repositories"))


@app_commands.command(name="repository", description="Display repository information")
@app_commands.describe(repository="Repository in owner/name format")
@has_level(PermissionLevel.MEMBER, module="github")
async def repository(interaction: Any, repository: str) -> None:
    """Show live information for a connected repository."""
    module = github_of(interaction)
    try:
        info = await module.services.repositories.info(interaction.guild.id, repository)
    except Exception as exc:
        await fail(interaction, "Could not load repository", exc)
        return
    embed = info_embed(
        info.slug,
        f"**Description:** {info.description or 'none'}\n"
        f"**Default branch:** `{info.default_branch}`\n"
        f"**Visibility:** {'private' if info.private else 'public'}\n"
        f"**URL:** {info.html_url}",
    )
    embed.url = info.html_url
    await interaction.response.send_message(embed=embed)


@app_commands.command(name="activity", description="Display recent repository activity")
@app_commands.describe(repository="Limit to one repository (optional)")
@has_level(PermissionLevel.MEMBER, module="github")
async def activity(interaction: Any, repository: str | None = None) -> None:
    """Show recorded activity for the server."""
    module = github_of(interaction)
    events = await module.services.repositories.activity(
        interaction.guild.id, slug=repository, limit=20
    )
    lines = [
        f"• `{event.repository}` · {event.event_type}: {event.message}"
        for event in events
    ]
    await send_pages(interaction, line_paginator(lines, "Recent activity"))


@app_commands.command(name="config", description="Configure GitHub notifications")
@app_commands.describe(
    channel="Channel for notifications (omit to keep current)",
    events="Comma-separated event types to enable",
    mention_role="Role to mention on each notification",
)
@has_level(PermissionLevel.ADMINISTRATOR, module="github")
async def config(
    interaction: Any,
    channel: GuildChannel | None = None,
    events: str | None = None,
    mention_role: Role | None = None,
) -> None:
    """Update notification settings for this server."""
    module = github_of(interaction)
    channel_id = getattr(channel, "id", None) if channel is not None else None
    # Discord integer options can't hold snowflake IDs, so take a Role instead.
    mention_role_id = getattr(mention_role, "id", mention_role)
    enabled = (
        {item.strip() for item in events.split(",") if item.strip()}
        if events is not None
        else None
    )
    if enabled is not None:
        unknown = enabled - set(DEFAULT_EVENTS)
        if unknown:
            await fail(
                interaction,
                "Unknown event types",
                ValueError(f"Unknown: {', '.join(sorted(unknown))}"),
            )
            return
    settings = await module.notifier.configure(
        interaction.guild.id,
        channel_id=channel_id,
        enabled_events=enabled,
        mention_role_id=mention_role_id,
    )
    await interaction.response.send_message(
        embed=success_embed(
            "Notification settings updated",
            f"**Channel:** {settings.channel_id or 'none'}\n"
            f"**Events:** {', '.join(sorted(settings.enabled_events)) or 'none'}",
        ),
        ephemeral=True,
    )


def setup(bot: Any, group: Any) -> None:
    """Register repository commands on a GitHub command group."""
    for command in (connect, disconnect, repos, repository, activity, config):
        group.add_command(command)
