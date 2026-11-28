"""Core permission system."""

from .checks import (
    PermissionCheckFailure,
    ensure_level,
    has_level,
    is_administrator,
    is_developer,
    is_moderator,
    is_owner,
    is_viewer,
)
from .manager import PermissionDenied, PermissionManager
from .roles import PermissionLevel, level_for_member, meets_required, parse_level

__all__ = [
    "PermissionLevel",
    "PermissionManager",
    "PermissionDenied",
    "PermissionCheckFailure",
    "has_level",
    "is_owner",
    "is_administrator",
    "is_developer",
    "is_moderator",
    "is_viewer",
    "ensure_level",
    "level_for_member",
    "meets_required",
    "parse_level",
]
