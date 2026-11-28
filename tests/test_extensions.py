"""Tests for the extension manager."""

import pytest

from core.extensions import ExtensionLoadError, ExtensionManager


class FakeBot:
    """Minimal discord.py extension surface."""

    def __init__(self, *, fail: str | None = None):
        self.extensions: dict[str, object] = {}
        self.fail = fail

    async def load_extension(self, name):
        if name == self.fail:
            raise RuntimeError("cannot load")
        self.extensions[name] = object()

    async def unload_extension(self, name):
        self.extensions.pop(name, None)

    async def reload_extension(self, name):
        if name not in self.extensions:
            raise RuntimeError("not loaded")


async def test_load_unload_and_reload(log):
    bot = FakeBot()
    manager = ExtensionManager(bot, log=log)

    await manager.load("core.commands.help")
    assert manager.is_loaded("core.commands.help")
    assert manager.loaded_names() == ["core.commands.help"]

    await manager.reload("core.commands.help")
    assert manager.failures == {}

    await manager.unload("core.commands.help")
    assert not manager.is_loaded("core.commands.help")


async def test_load_failure_is_recorded_and_raised(log):
    bot = FakeBot(fail="broken.module")
    manager = ExtensionManager(bot, log=log)

    with pytest.raises(ExtensionLoadError):
        await manager.load("broken.module")
    assert "broken.module" in manager.failures
    log.exception.assert_called()


async def test_load_all_continues_after_failure(log):
    bot = FakeBot(fail="broken.module")
    manager = ExtensionManager(
        bot,
        initial_extensions=("good.one", "broken.module", "good.two"),
        log=log,
    )

    assert await manager.load_all() == ["good.one", "good.two"]
    assert manager.loaded_names() == ["good.one", "good.two"]


async def test_unload_all(log):
    bot = FakeBot()
    manager = ExtensionManager(bot, initial_extensions=("a.one", "a.two"), log=log)
    await manager.load_all()

    await manager.unload_all()

    assert manager.loaded_names() == []


def test_per_guild_enablement(log):
    manager = ExtensionManager(FakeBot(), log=log)

    assert manager.is_enabled_for_guild("github", 1)
    manager.set_guild_enabled(1, "github", False)
    assert not manager.is_enabled_for_guild("github", 1)
    assert manager.is_enabled_for_guild("github", 2)
    assert manager.disabled_in_guild(1) == ["github"]

    manager.set_guild_enabled(1, "github", True)
    assert manager.disabled_in_guild(1) == []
