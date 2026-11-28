"""Tests for permission levels, manager, and interaction checks."""

from types import SimpleNamespace

import pytest
from discord import app_commands

from core.permissions import (
    PermissionCheckFailure,
    PermissionDenied,
    PermissionLevel,
    PermissionManager,
    ensure_level,
    has_level,
    level_for_member,
    meets_required,
    parse_level,
)
from tests.doubles import Role, make_member


def test_parse_level_accepts_names_integers_and_levels():
    assert parse_level("owner") is PermissionLevel.OWNER
    assert parse_level(" MOD ") is PermissionLevel.MODERATOR
    assert parse_level(4) is PermissionLevel.ADMINISTRATOR
    assert parse_level(PermissionLevel.VIEWER) is PermissionLevel.VIEWER
    with pytest.raises(ValueError):
        parse_level("wizard")
    with pytest.raises(ValueError):
        parse_level(True)


def test_level_ordering():
    assert PermissionLevel.VIEWER < PermissionLevel.MEMBER < PermissionLevel.OWNER
    assert meets_required(PermissionLevel.OWNER, PermissionLevel.MODERATOR)
    assert not meets_required(PermissionLevel.MEMBER, PermissionLevel.MODERATOR)


def test_level_for_member_resolution():
    assert level_for_member(make_member(7), owner_ids={7}) is PermissionLevel.OWNER
    assert level_for_member(make_member(8), developer_ids={8}) is PermissionLevel.DEVELOPER
    assert level_for_member(make_member(9, administrator=True)) is PermissionLevel.ADMINISTRATOR
    assert level_for_member(make_member(10, moderate_members=True)) is PermissionLevel.MODERATOR
    assert level_for_member(make_member(11)) is PermissionLevel.MEMBER
    assert level_for_member(
        make_member(12, roles=(Role(5),)), role_levels={5: PermissionLevel.VIEWER}
    ) is PermissionLevel.VIEWER
    assert level_for_member(
        make_member(13, roles=(Role(5), Role(6))),
        role_levels={5: PermissionLevel.MODERATOR, 6: PermissionLevel.DEVELOPER},
    ) is PermissionLevel.DEVELOPER


def test_manager_overrides_and_module_requirements(log):
    manager = PermissionManager(owner_ids={99}, log=log)
    member = make_member(1)
    guild = member.guild

    assert manager.level_for(member) is PermissionLevel.MEMBER
    manager.set_guild_override(guild.id, member.id, "moderator")
    assert manager.level_for(member) is PermissionLevel.MODERATOR
    assert manager.has_level(member, PermissionLevel.MODERATOR, guild=guild)

    manager.clear_guild_override(guild.id, member.id)
    manager.set_module_permission("github", PermissionLevel.DEVELOPER)
    assert not manager.has_level(member, PermissionLevel.VIEWER, guild=guild, module="github")
    with pytest.raises(PermissionDenied) as excinfo:
        manager.require(member, PermissionLevel.VIEWER, guild=guild, module="github")
    assert excinfo.value.required is PermissionLevel.DEVELOPER
    assert excinfo.value.actual is PermissionLevel.MEMBER
    log.warning.assert_called()


def test_manager_role_levels_are_guild_scoped(log):
    manager = PermissionManager(log=log)
    manager.set_role_level(100, 5, PermissionLevel.MODERATOR)
    member = make_member(1, guild_id=100, roles=(Role(5),))

    assert manager.level_for(member) is PermissionLevel.MODERATOR
    assert manager.level_for(make_member(2, guild_id=200, roles=(Role(5),))) is PermissionLevel.MEMBER


async def test_ensure_level_authorizes_and_denies(log):
    manager = PermissionManager(owner_ids={7}, log=log)
    client = SimpleNamespace(permissions=manager)
    owner = make_member(7)
    member = make_member(8)

    allowed = SimpleNamespace(client=client, user=owner, guild=owner.guild)
    denied = SimpleNamespace(client=client, user=member, guild=member.guild)

    assert await ensure_level(allowed, PermissionLevel.OWNER) is True
    with pytest.raises(PermissionCheckFailure):
        await ensure_level(denied, PermissionLevel.OWNER)


async def test_has_level_decorator():
    manager = PermissionManager(owner_ids={7})
    interaction = SimpleNamespace(
        client=SimpleNamespace(permissions=manager),
        user=make_member(7),
        guild=None,
    )

    @has_level(PermissionLevel.OWNER)
    async def command(interaction):
        return True

    checks = getattr(command, "__discord_app_commands_checks__", [])
    assert checks
    assert await checks[0](interaction) is True


def test_manager_from_missing_bot_raises():
    interaction = SimpleNamespace(client=SimpleNamespace(), user=make_member(1))
    from core.permissions.checks import manager_from

    with pytest.raises(RuntimeError):
        manager_from(interaction)


def test_check_failure_is_discord_check_failure():
    assert issubclass(PermissionCheckFailure, app_commands.CheckFailure)
