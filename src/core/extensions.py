"""Extension (module) loading and per-guild enablement."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .logger import get_logger


class ExtensionLoadError(RuntimeError):
    """Raised when an extension cannot be loaded, unloaded, or reloaded."""


class ExtensionManager:
    """Wrap discord.py's extension system with error handling and tracking."""

    def __init__(
        self,
        bot: Any,
        *,
        initial_extensions: Iterable[str] = (),
        log: Any = None,
    ) -> None:
        self.bot = bot
        self.log = log if log is not None else get_logger()
        self.initial_extensions: tuple[str, ...] = tuple(initial_extensions)
        self.failures: dict[str, str] = {}
        self._disabled: dict[int | None, set[str]] = {}

    def loaded_names(self) -> list[str]:
        """Return the names of currently loaded extensions."""
        return sorted(getattr(self.bot, "extensions", {}))

    def is_loaded(self, name: str) -> bool:
        """Return whether ``name`` is currently loaded."""
        return name in getattr(self.bot, "extensions", {})

    async def load(self, name: str) -> None:
        """Load one extension, raising :class:`ExtensionLoadError` on failure."""
        try:
            await self.bot.load_extension(name)
        except Exception as exc:
            self.failures[name] = str(exc)
            self.log.exception("extension.load_failed name={} error={}", name, exc)
            raise ExtensionLoadError(f"Failed to load extension '{name}': {exc}") from exc
        self.failures.pop(name, None)
        self.log.info("extension.loaded name={}", name)

    async def unload(self, name: str) -> None:
        """Unload one extension."""
        if not self.is_loaded(name):
            return
        try:
            await self.bot.unload_extension(name)
        except Exception as exc:
            self.log.exception("extension.unload_failed name={} error={}", name, exc)
            raise ExtensionLoadError(f"Failed to unload extension '{name}': {exc}") from exc
        self.log.info("extension.unloaded name={}", name)

    async def reload(self, name: str) -> None:
        """Reload one extension."""
        try:
            await self.bot.reload_extension(name)
        except Exception as exc:
            self.failures[name] = str(exc)
            self.log.exception("extension.reload_failed name={} error={}", name, exc)
            raise ExtensionLoadError(f"Failed to reload extension '{name}': {exc}") from exc
        self.failures.pop(name, None)
        self.log.info("extension.reloaded name={}", name)

    async def load_all(self) -> list[str]:
        """Load every configured extension, recording but not raising failures."""
        loaded: list[str] = []
        for name in self.initial_extensions:
            try:
                await self.load(name)
                loaded.append(name)
            except ExtensionLoadError:
                continue
        return loaded

    async def unload_all(self) -> None:
        """Unload every currently loaded extension."""
        for name in list(self.loaded_names()):
            await self.unload(name)

    def set_guild_enabled(self, guild_id: int | None, name: str, enabled: bool) -> None:
        """Enable or disable an extension in one guild (``None`` = global)."""
        disabled = self._disabled.setdefault(guild_id, set())
        if enabled:
            disabled.discard(name)
        else:
            disabled.add(name)

    def is_enabled_for_guild(self, name: str, guild_id: int | None) -> bool:
        """Return whether an extension is enabled in ``guild_id``."""
        return name not in self._disabled.get(guild_id, set())

    def disabled_in_guild(self, guild_id: int | None) -> list[str]:
        """Return the extensions disabled in ``guild_id``."""
        return sorted(self._disabled.get(guild_id, set()))
