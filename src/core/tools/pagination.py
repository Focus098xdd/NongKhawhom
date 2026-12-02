"""Reusable paginated views for large results."""

from __future__ import annotations

from typing import Any, Sequence

import discord
from discord import ui

from .embeds import base_embed


class Paginator:
    """Hold a sequence of pages and render them as embeds.

    Pages may be plain strings (rendered into a numbered embed) or ready-made
    :class:`discord.Embed` objects.
    """

    def __init__(
        self,
        pages: Sequence[str | discord.Embed],
        *,
        title: str | None = None,
    ) -> None:
        if not pages:
            raise ValueError("A paginator requires at least one page.")
        self.pages: tuple[str | discord.Embed, ...] = tuple(pages)
        self.title = title

    @property
    def page_count(self) -> int:
        """Number of available pages."""
        return len(self.pages)

    def get_page(self, index: int) -> str | discord.Embed:
        """Return the page at ``index``, clamping out-of-range values."""
        return self.pages[max(0, min(index, self.page_count - 1))]

    def render(self, index: int) -> discord.Embed:
        """Render a page as an embed with a ``Page X/Y`` footer."""
        page = self.get_page(index)
        if isinstance(page, discord.Embed):
            embed = page
            previous_footer = embed.footer.text or ""
            footer = f"Page {index + 1}/{self.page_count}"
            embed.set_footer(text=f"{previous_footer} • {footer}" if previous_footer else footer)
            return embed
        return base_embed(
            self.title,
            page,
            footer=f"Page {index + 1}/{self.page_count} • Khawhom",
        )


class PaginatorView(ui.View):
    """Interactive view with previous/next buttons for a :class:`Paginator`."""

    def __init__(
        self,
        paginator: Paginator,
        *,
        owner_id: int | None = None,
        timeout: float | None = 180.0,
    ) -> None:
        super().__init__(timeout=timeout)
        self.paginator = paginator
        self.owner_id = owner_id
        self.index = 0

    def _allowed(self, interaction: discord.Interaction) -> bool:
        return self.owner_id is None or interaction.user.id == self.owner_id

    def current_embed(self) -> discord.Embed:
        """Embed for the currently selected page."""
        return self.paginator.render(self.index)

    async def _refresh(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(
            embed=self.current_embed(), view=self
        )

    @ui.button(label="◀", style=discord.ButtonStyle.secondary, custom_id="core:page:prev")
    async def previous(
        self, interaction: discord.Interaction, _button: ui.Button
    ) -> None:
        """Move to the previous page."""
        if not self._allowed(interaction):
            await interaction.response.send_message("This pagination is not yours.", ephemeral=True)
            return
        self.index = max(0, self.index - 1)
        await self._refresh(interaction)

    @ui.button(label="▶", style=discord.ButtonStyle.secondary, custom_id="core:page:next")
    async def next(
        self, interaction: discord.Interaction, _button: ui.Button
    ) -> None:
        """Move to the next page."""
        if not self._allowed(interaction):
            await interaction.response.send_message("This pagination is not yours.", ephemeral=True)
            return
        self.index = min(self.paginator.page_count - 1, self.index + 1)
        await self._refresh(interaction)

    async def send(self, interaction: discord.Interaction, *, ephemeral: bool = False) -> Any:
        """Send the first page and attach this view."""
        await interaction.response.send_message(
            embed=self.current_embed(), view=self, ephemeral=ephemeral
        )
        return interaction
