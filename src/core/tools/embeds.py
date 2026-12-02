"""Consistent embed construction shared by all Khawhom modules."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import discord

EMBED_LIMIT = 4096

COLORS: dict[str, discord.Color] = {
    "info": discord.Color.blurple(),
    "success": discord.Color.green(),
    "warning": discord.Color.orange(),
    "error": discord.Color.red(),
}


def truncate(text: str, limit: int = EMBED_LIMIT) -> str:
    """Cut ``text`` to Discord's field/description limit with an ellipsis."""
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"


def base_embed(
    title: str | None = None,
    description: str | None = None,
    *,
    kind: str = "info",
    color: discord.Color | int | None = None,
    timestamp: datetime | None = None,
    footer: str | None = "Khawhom",
) -> discord.Embed:
    """Create a standard Khawhom embed with timestamp and footer."""
    embed_color: Any = color if color is not None else COLORS.get(kind, COLORS["info"])
    embed = discord.Embed(
        title=title,
        description=truncate(description) if description is not None else None,
        color=embed_color,
        timestamp=timestamp or datetime.now(timezone.utc),
    )
    if footer:
        embed.set_footer(text=footer)
    return embed


def info_embed(title: str, description: str | None = None, **kwargs: Any) -> discord.Embed:
    """Create an informational embed."""
    return base_embed(title, description, kind="info", **kwargs)


def success_embed(title: str, description: str | None = None, **kwargs: Any) -> discord.Embed:
    """Create an embed for a successful operation."""
    return base_embed(title, description, kind="success", **kwargs)


def warning_embed(title: str, description: str | None = None, **kwargs: Any) -> discord.Embed:
    """Create an embed for a recoverable problem."""
    return base_embed(title, description, kind="warning", **kwargs)


def error_embed(title: str, description: str | None = None, **kwargs: Any) -> discord.Embed:
    """Create an embed for a failed operation."""
    return base_embed(title, description, kind="error", **kwargs)
