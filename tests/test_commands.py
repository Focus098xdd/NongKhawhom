"""Tests for Core command registration and helpers."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from core import KhawHomBot, Settings
from core.commands.help import build_help_pages, command_lines
from core.extensions import ExtensionManager


def test_help_helpers_flatten_and_chunk_commands():
    bot = SimpleNamespace(
        tree=SimpleNamespace(
            get_commands=lambda: [
                SimpleNamespace(name="khawhom", description="Bot commands", commands=[]),
                SimpleNamespace(name="help", description="Show help"),
            ]
        )
    )
    lines = command_lines(bot)
    assert any("/khawhom" in line for line in lines)
    assert any("/help" in line for line in lines)

    pages = build_help_pages(bot, page_size=1)
    assert pages == [lines[0], lines[1]]


async def test_loading_command_extensions_registers_groups():
    bot = KhawHomBot(settings=Settings())
    manager = ExtensionManager(
        bot,
        initial_extensions=("core.commands.help", "core.commands.system"),
    )
    await manager.load_all()

    names = {command.name: command for command in bot.tree.get_commands()}
    assert set(names) == {"help", "khawhom", "server"}
    assert len(names["khawhom"].commands) == 5
    assert len(names["server"].commands) == 5

    await manager.unload_all()
    assert bot.tree.get_commands() == []


async def test_reload_command_requires_administrator():
    bot = KhawHomBot(settings=Settings())
    manager = ExtensionManager(bot, initial_extensions=("core.commands.system",))
    await manager.load_all()

    reload_command = next(
        command for command in bot.tree.get_commands()[0].commands if command.name == "reload"
    )
    assert reload_command.checks

    interaction = SimpleNamespace(
        client=bot,
        user=SimpleNamespace(id=1),
        guild=None,
        response=SimpleNamespace(send_message=AsyncMock()),
    )
    bot.modules.reload = AsyncMock()
    from core.permissions import PermissionDenied

    bot.permissions.require = MagicMock(side_effect=PermissionDenied("administrator", "member"))
    from core.permissions.checks import PermissionCheckFailure

    try:
        await reload_command.checks[0](interaction)
    except PermissionCheckFailure:
        pass
    else:
        raise AssertionError("expected PermissionCheckFailure")

    bot.permissions.require.assert_called_once()
    await manager.unload_all()
