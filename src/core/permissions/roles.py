"""Permission levels and Discord-to-KhawHom role resolution."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import IntEnum
from typing import Any

LEVEL_NAMES: dict[str, "PermissionLevel"] = {}


class PermissionLevel(IntEnum):
    """Ordered access levels. Higher values grant more access."""

    VIEWER = 0
    MEMBER = 1
    MODERATOR = 2
    DEVELOPER = 3
    ADMINISTRATOR = 4
    OWNER = 5


LEVEL_NAMES.update(
    {
        "viewer": PermissionLevel.VIEWER,
        "read": PermissionLevel.VIEWER,
        "member": PermissionLevel.MEMBER,
        "user": PermissionLevel.MEMBER,
        "moderator": PermissionLevel.MODERATOR,
        "mod": PermissionLevel.MODERATOR,
        "developer": PermissionLevel.DEVELOPER,
        "dev": PermissionLevel.DEVELOPER,
        "administrator": PermissionLevel.ADMINISTRATOR,
        "admin": PermissionLevel.ADMINISTRATOR,
        "owner": PermissionLevel.OWNER,
    }
)


def parse_level(value: str | int | PermissionLevel) -> PermissionLevel:
    """Convert a name, integer, or level into a :class:`PermissionLevel`."""
    if isinstance(value, PermissionLevel):
        return value
    if isinstance(value, bool):
        raise ValueError(f"Invalid permission level: {value!r}")
    if isinstance(value, int):
        return PermissionLevel(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized.isdigit():
            return PermissionLevel(int(normalized))
        if normalized in LEVEL_NAMES:
            return LEVEL_NAMES[normalized]
    raise ValueError(f"Unknown permission level: {value!r}")


def meets_required(actual: PermissionLevel, required: PermissionLevel) -> bool:
    """Return whether ``actual`` satisfies ``required``."""
    return PermissionLevel(actual) >= PermissionLevel(required)


def level_for_member(
    member: Any,
    *,
    owner_ids: Iterable[int] = (),
    developer_ids: Iterable[int] = (),
    role_levels: Mapping[int, PermissionLevel] | None = None,
) -> PermissionLevel:
    """Resolve a Discord member to a KhawHom permission level.

    Resolution order (first match wins): owner ID, developer ID, Discord
    administrator, then explicitly configured role levels. Discord's
    ``moderate_members`` permission grants MODERATOR when no role level is
    higher. Everyone else is a MEMBER.
    """
    owner_ids = frozenset(owner_ids)
    developer_ids = frozenset(developer_ids)
    member_id = getattr(member, "id", None)

    if member_id is not None and member_id in owner_ids:
        return PermissionLevel.OWNER
    if member_id is not None and member_id in developer_ids:
        return PermissionLevel.DEVELOPER

    permissions = getattr(member, "guild_permissions", None)
    if permissions is not None and getattr(permissions, "administrator", False):
        return PermissionLevel.ADMINISTRATOR

    configured: list[PermissionLevel] = []
    if role_levels:
        for role in getattr(member, "roles", ()) or ():
            level = role_levels.get(getattr(role, "id", None))
            if level is not None:
                configured.append(parse_level(level))

    level = max(configured) if configured else PermissionLevel.MEMBER
    if (
        level < PermissionLevel.MODERATOR
        and permissions is not None
        and getattr(permissions, "moderate_members", False)
    ):
        level = PermissionLevel.MODERATOR
    return level
