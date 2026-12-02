"""Tests for bot construction and lifecycle wiring."""

from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from core import ConfigurationError, KhawhomBot, Settings
from core.permissions import PermissionManager


def test_bot_shares_core_services(log):
    settings = Settings()
    permissions = PermissionManager(log=log)
    bot = KhawhomBot(settings=settings, log=log, permissions=permissions)

    assert bot.settings is settings
    assert bot.permissions is permissions
    assert bot.log is log
    assert bot.modules.bot is bot
    assert bot.notifications is bot.notifications


def test_default_intents_are_configured():
    settings = Settings()
    bot = KhawhomBot(settings=settings)

    assert bot.intents.members is True
    assert bot.intents.message_content is settings.enable_message_content


def test_run_requires_a_token():
    from pydantic import SecretStr

    empty = Settings(_env_file=None, discord_token=SecretStr(""))
    bot = KhawhomBot(settings=empty)
    with pytest.raises(ConfigurationError):
        bot.run()


async def test_sync_commands_uses_guild_ids(log):
    settings = Settings()
    settings.sync_guild_ids = (10, 20)
    bot = KhawhomBot(settings=settings, log=log)
    bot.tree.sync = AsyncMock()

    await bot.sync_commands()

    assert bot.tree.sync.await_count == 2
    assert [call.kwargs["guild"].id for call in bot.tree.sync.await_args_list] == [10, 20]


async def test_setup_hook_loads_modules_and_syncs(log):
    settings = Settings(_env_file=None, dashboard_enabled=False)
    bot = KhawhomBot(settings=settings, log=log)
    bot.modules.load_all = AsyncMock(return_value=[])
    bot.sync_commands = AsyncMock()

    await bot.setup_hook()

    bot.modules.load_all.assert_awaited_once()
    bot.sync_commands.assert_awaited_once()


async def test_close_logs_shutdown(log):
    bot = KhawhomBot(settings=Settings(), log=log)
    await bot.close()
    log.info.assert_any_call("bot.shutting_down")


def test_bot_is_a_discord_py_bot():
    from discord.ext import commands

    assert issubclass(KhawhomBot, commands.Bot)
    assert isinstance(KhawhomBot(settings=Settings()).intents, discord.Intents)
