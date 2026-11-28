"""Tests for shared Discord utilities."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from core.tools import (
    COLORS,
    ConfirmationView,
    NotificationService,
    Paginator,
    PaginatorView,
    base_embed,
    error_embed,
    info_embed,
    success_embed,
    truncate,
    warning_embed,
)


def test_embeds_use_consistent_colors_and_timestamps():
    assert info_embed("Info").color == COLORS["info"]
    assert success_embed("OK").color == COLORS["success"]
    assert warning_embed("Careful").color == COLORS["warning"]
    assert error_embed("Failed").color == COLORS["error"]
    assert base_embed("X").timestamp is not None
    assert base_embed("X", footer=None).footer.text is None


def test_truncate_respects_limit():
    assert truncate("short") == "short"
    assert len(truncate("x" * 5000, 100)) == 100
    assert truncate("x" * 5000, 100).endswith("…")


def test_paginator_clamps_and_renders_pages():
    paginator = Paginator(["one", "two"], title="Pages")
    assert paginator.page_count == 2
    assert paginator.get_page(99) == "two"
    assert paginator.get_page(-5) == "one"
    assert "Page 1/2" in paginator.render(0).footer.text

    embedded = discord.Embed(title="Custom", description="body")
    assert "Page 1/1" in Paginator([embedded]).render(0).footer.text

    with pytest.raises(ValueError):
        Paginator([])


async def test_paginator_view_navigates_and_checks_owner(fake_interaction):
    view = PaginatorView(Paginator(["a", "b"]), owner_id=1)
    interaction = fake_interaction(user_id=1)

    await view.send(interaction)
    interaction.response.send_message.assert_awaited_once()

    await view.next.callback(interaction)
    assert view.index == 1
    interaction.response.edit_message.assert_awaited_once()

    other = fake_interaction(user_id=2)
    await view.previous.callback(other)
    assert view.index == 1
    assert other.response.send_message.await_args.kwargs["ephemeral"] is True


async def test_confirmation_view_sets_result_and_stops(fake_interaction):
    view = ConfirmationView(owner_id=1, timeout=5)
    interaction = fake_interaction(user_id=1)

    await view.confirm.callback(interaction)

    assert view.result is True
    assert interaction.response.send_message.await_count == 1


async def test_confirmation_view_timeout_denies():
    view = ConfirmationView(timeout=0.01)
    await view.on_timeout()
    assert view.result is False


async def test_confirm_helper_waits_for_view(fake_interaction):
    interaction = fake_interaction(user_id=1)

    async def send_message(**kwargs):
        view = kwargs["view"]
        view.result = True
        view.stop()

    interaction.response.send_message.side_effect = send_message

    from core.tools.confirmations import confirm

    assert await confirm(interaction, title="Sure?") is True
    assert interaction.response.send_message.await_args.kwargs["ephemeral"] is True


async def test_notification_service_sends_and_handles_failures():
    user = SimpleNamespace(send=AsyncMock())
    channel = SimpleNamespace(send=AsyncMock())
    bot = SimpleNamespace(
        get_user=lambda _id: user,
        fetch_user=AsyncMock(),
        get_channel=lambda _id: channel,
        fetch_channel=AsyncMock(),
        log=MagicMock(),
    )
    service = NotificationService(bot)

    assert await service.send_to_user(1, title="Hi", message="There") is True
    assert await service.send_to_channel(2, title="Hi", message="There") is True
    assert user.send.await_args.kwargs["embed"].title == "Hi"

    bot.get_user = lambda _id: None
    bot.fetch_user = AsyncMock(side_effect=discord.DiscordException("no user"))
    assert await service.send_to_user(3, title="Hi", message="There") is False
    bot.log.warning.assert_called()
