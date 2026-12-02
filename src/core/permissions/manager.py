"""Centralized authorization for all Khawhom modules."""

from __future__ import annotations

from typing import Any

from ..logger import get_logger
from .roles import PermissionLevel, level_for_member, meets_required, parse_level

DEFAULT_MODULE_LEVEL = PermissionLevel.MEMBER


class PermissionDenied(PermissionError):
    """Raised when a member does not satisfy a permission requirement."""

    def __init__(
        self,
        required: PermissionLevel,
        actual: PermissionLevel | None = None,
        *,
        module: str | None = None,
        message: str | None = None,
    ) -> None:
        self.required = parse_level(required)
        self.actual = parse_level(actual) if actual is not None else None
        self.module = module
        self.message = message or self._default_message()
        super().__init__(self.message)

    def _default_message(self) -> str:
        actual = self.actual.name if self.actual is not None else "unknown"
        scope = f" for module '{self.module}'" if self.module else ""
        return f"Requires {self.required.name} access{scope} (current: {actual})."


class PermissionManager:
    """Resolve and enforce access levels for Discord members.

    The manager is owned by Core and shared with every other module. It
    supports global owner/developer IDs, per-guild user overrides, per-guild
    role mappings, and per-module minimum levels.
    """

    def __init__(
        self,
        *,
        owner_ids: Any = (),
        developer_ids: Any = (),
        log: Any = None,
        overrides: Any = None,
        role_levels: Any = None,
        module_permissions: Any = None,
    ) -> None:
        self.owner_ids = frozenset(owner_ids)
        self.developer_ids = frozenset(developer_ids)
        self.log = log if log is not None else get_logger()
        self._overrides: dict[tuple[int | None, int], PermissionLevel] = {}
        self._role_levels: dict[int | None, dict[int, PermissionLevel]] = {}
        self._module_permissions: dict[str, PermissionLevel] = {}

        for (guild_id, user_id), level in (overrides or {}).items():
            self.set_guild_override(guild_id, user_id, level)
        for guild_id, roles in (role_levels or {}).items():
            for role_id, level in roles.items():
                self.set_role_level(guild_id, role_id, level)
        for module, level in (module_permissions or {}).items():
            self.set_module_permission(module, level)

    @staticmethod
    def _guild_id(member: Any, guild: Any = None) -> int | None:
        if guild is not None:
            return getattr(guild, "id", None)
        member_guild = getattr(member, "guild", None)
        return getattr(member_guild, "id", None) if member_guild is not None else None

    def level_for(self, member: Any, *, guild: Any = None) -> PermissionLevel:
        """Return the effective level of ``member`` in ``guild``."""
        guild_id = self._guild_id(member, guild)
        member_id = getattr(member, "id", None)
        override = self._overrides.get((guild_id, member_id))
        if override is not None:
            return override
        return level_for_member(
            member,
            owner_ids=self.owner_ids,
            developer_ids=self.developer_ids,
            role_levels=self._role_levels.get(guild_id, {}),
        )

    def module_level(self, module: str) -> PermissionLevel:
        """Return the minimum level required to use ``module``."""
        return self._module_permissions.get(module, DEFAULT_MODULE_LEVEL)

    def has_level(
        self,
        member: Any,
        required: PermissionLevel | str | int,
        *,
        guild: Any = None,
        module: str | None = None,
    ) -> bool:
        """Return whether ``member`` satisfies all requested requirements."""
        effective = parse_level(required)
        if module is not None:
            effective = max(effective, self.module_level(module))
        return meets_required(self.level_for(member, guild=guild), effective)

    def require(
        self,
        member: Any,
        required: PermissionLevel | str | int,
        *,
        guild: Any = None,
        module: str | None = None,
    ) -> PermissionLevel:
        """Authorize ``member`` or raise :class:`PermissionDenied`."""
        effective = parse_level(required)
        if module is not None:
            effective = max(effective, self.module_level(module))
        actual = self.level_for(member, guild=guild)

        if not meets_required(actual, effective):
            self.log.warning(
                "permission.denied user={} guild={} required={} actual={} module={}",
                getattr(member, "id", None),
                self._guild_id(member, guild),
                effective.name,
                actual.name,
                module,
            )
            raise PermissionDenied(effective, actual, module=module)

        self.log.debug(
            "permission.granted user={} level={} module={}",
            getattr(member, "id", None),
            actual.name,
            module,
        )
        return actual

    def set_guild_override(
        self, guild_id: int | None, user_id: int, level: PermissionLevel | str | int
    ) -> None:
        """Grant a fixed level to one user in one guild (``None`` = global)."""
        self._overrides[(guild_id, user_id)] = parse_level(level)

    def clear_guild_override(self, guild_id: int | None, user_id: int) -> None:
        """Remove a user override."""
        self._overrides.pop((guild_id, user_id), None)

    def set_role_level(
        self,
        guild_id: int | None,
        role_id: int,
        level: PermissionLevel | str | int,
    ) -> None:
        """Map a Discord role to a Khawhom permission level in a guild."""
        self._role_levels.setdefault(guild_id, {})[role_id] = parse_level(level)

    def set_module_permission(
        self, module: str, level: PermissionLevel | str | int
    ) -> None:
        """Set the minimum level required to use a module."""
        self._module_permissions[module] = parse_level(level)
