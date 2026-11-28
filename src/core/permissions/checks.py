"""Reusable discord.py checks built on Core's permission manager."""

from __future__ import annotations

from typing import Any, Callable

import discord
from discord import app_commands

from .manager import PermissionDenied
from .roles import PermissionLevel


class PermissionCheckFailure(app_commands.CheckFailure):
    """Raised to the command handler when an interaction is unauthorized."""


def manager_from(interaction: discord.Interaction) -> Any:
    """Return the permission manager attached to the interaction's bot."""
    client = getattr(interaction, "client", None)
    manager = getattr(client, "permissions", None)
    if manager is None or not hasattr(manager, "require"):
        raise RuntimeError(
            "KhawHomBot.permissions is not configured; cannot authorize interaction."
        )
    return manager


async def ensure_level(
    interaction: discord.Interaction,
    level: PermissionLevel | str | int,
    *,
    module: str | None = None,
) -> bool:
    """Authorize an interaction, raising a discord.py check failure on denial."""
    manager = manager_from(interaction)
    try:
        manager.require(
            interaction.user,
            level,
            guild=getattr(interaction, "guild", None),
            module=module,
        )
    except PermissionDenied as exc:
        raise PermissionCheckFailure(str(exc)) from exc
    return True


def has_level(
    level: PermissionLevel | str | int, *, module: str | None = None
) -> Callable[[Any], Any]:
    """Return an ``app_commands.check`` decorator for the given level."""

    async def predicate(interaction: discord.Interaction) -> bool:
        return await ensure_level(interaction, level, module=module)

    return app_commands.check(predicate)


def is_owner() -> Callable[[Any], Any]:
    """Restrict a command to KhawHom owners."""
    return has_level(PermissionLevel.OWNER)


def is_administrator() -> Callable[[Any], Any]:
    """Restrict a command to administrators and owners."""
    return has_level(PermissionLevel.ADMINISTRATOR)


def is_developer() -> Callable[[Any], Any]:
    """Restrict a command to developers and above."""
    return has_level(PermissionLevel.DEVELOPER)


def is_moderator() -> Callable[[Any], Any]:
    """Restrict a command to moderators and above."""
    return has_level(PermissionLevel.MODERATOR)


def is_viewer() -> Callable[[Any], Any]:
    """Allow any viewer or above (the default for read-only commands)."""
    return has_level(PermissionLevel.VIEWER)
