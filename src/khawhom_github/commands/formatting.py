"""Shared command helpers."""

from __future__ import annotations

from typing import Any

from core.tools.embeds import error_embed
from core.tools.pagination import Paginator, PaginatorView


def github_of(interaction: Any) -> Any:
    """Return the GitHub module attached to the bot."""
    module = getattr(getattr(interaction, "client", None), "github", None)
    if module is None:
        raise RuntimeError("GitHub module is not initialized on this bot.")
    return module


async def fail(interaction: Any, title: str, exc: BaseException) -> None:
    """Send a consistent ephemeral error response."""
    await interaction.response.send_message(
        embed=error_embed(title, str(exc)), ephemeral=True
    )


def line_paginator(lines: list[str], title: str, *, empty: str = "No results.") -> Paginator:
    """Build a paginator from formatted lines."""
    return Paginator(lines or [empty], title=title)


async def send_pages(interaction: Any, paginator: Paginator) -> None:
    """Send a paginator bound to the invoking user."""
    await PaginatorView(paginator, owner_id=interaction.user.id).send(interaction)
