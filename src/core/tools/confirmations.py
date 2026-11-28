"""Reusable confirmation views for sensitive actions."""

from __future__ import annotations

from typing import Any

import discord
from discord import ui

from .embeds import info_embed, warning_embed


class ConfirmationView(ui.View):
    """A Confirm/Cancel view whose ``result`` is set when the view stops."""

    def __init__(
        self,
        *,
        owner_id: int | None = None,
        timeout: float | None = 60.0,
    ) -> None:
        super().__init__(timeout=timeout)
        self.owner_id = owner_id
        self.result: bool | None = None

    async def _finish(self, interaction: discord.Interaction, result: bool) -> None:
        if self.owner_id is not None and interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Only the invoker can confirm this action.", ephemeral=True
            )
            return
        self.result = result
        if result:
            embed = info_embed("Confirmed", "Proceeding…")
        else:
            embed = warning_embed("Cancelled", "The action was cancelled.")
        await interaction.response.send_message(embed=embed, ephemeral=True)
        self.stop()

    @ui.button(label="Confirm", style=discord.ButtonStyle.danger, custom_id="core:confirm:yes")
    async def confirm(
        self, interaction: discord.Interaction, _button: ui.Button
    ) -> None:
        """Approve the action."""
        await self._finish(interaction, True)

    @ui.button(label="Cancel", style=discord.ButtonStyle.secondary, custom_id="core:confirm:no")
    async def cancel(
        self, interaction: discord.Interaction, _button: ui.Button
    ) -> None:
        """Decline the action."""
        await self._finish(interaction, False)

    async def on_timeout(self) -> None:
        """Treat a timeout as a decline."""
        self.result = False
        self.stop()


async def confirm(
    interaction: discord.Interaction,
    *,
    title: str = "Are you sure?",
    description: str | None = None,
    danger: bool = False,
    timeout: float | None = 60.0,
) -> bool:
    """Ask the invoker to confirm an action and wait for their choice."""
    embed = (warning_embed if danger else info_embed)(title, description)
    view = ConfirmationView(owner_id=interaction.user.id, timeout=timeout)
    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
    await view.wait()
    return view.result is True
