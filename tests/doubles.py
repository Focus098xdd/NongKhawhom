"""Small data doubles used by permission tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Role:
    id: int
    name: str = "role"


@dataclass
class Permissions:
    administrator: bool = False
    moderate_members: bool = False


@dataclass
class Guild:
    id: int
    name: str = "Test Guild"


@dataclass
class Member:
    id: int
    guild: Guild | None = None
    guild_permissions: Permissions | None = None
    roles: tuple[Role, ...] = field(default_factory=tuple)
    bot: bool = False


def make_member(
    member_id: int = 1,
    *,
    guild_id: int | None = 100,
    administrator: bool = False,
    moderate_members: bool = False,
    roles: Any = (),
) -> Member:
    guild = Guild(guild_id) if guild_id is not None else None
    return Member(
        id=member_id,
        guild=guild,
        guild_permissions=Permissions(administrator, moderate_members),
        roles=tuple(roles),
    )
