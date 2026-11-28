"""Slash command tests."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from core import KhawHomBot, Settings
from khawhom_github.commands import GithubGroup
from khawhom_github.commands import commits as commits_cmd
from khawhom_github.commands import issues as issues_cmd
from khawhom_github.commands import pull_requests as pr_cmd
from khawhom_github.commands import releases as releases_cmd
from khawhom_github.commands import repositories as repos_cmd
from khawhom_github.models.repository import Repository


@pytest.fixture
def module():
    """A GitHub module double with async service methods."""
    return SimpleNamespace(
        services=SimpleNamespace(
            repositories=SimpleNamespace(
                connect=AsyncMock(
                    return_value=Repository(
                        guild_id=100, installation_id=1, owner="a", name="b"
                    )
                ),
                disconnect=AsyncMock(return_value=True),
                list=AsyncMock(return_value=[]),
                info=AsyncMock(
                    return_value=Repository(
                        guild_id=100, installation_id=1, owner="a", name="b"
                    )
                ),
                activity=AsyncMock(return_value=[]),
                commits=AsyncMock(return_value=[]),
            ),
            pull_requests=SimpleNamespace(
                list=AsyncMock(return_value=[]), get=AsyncMock()
            ),
            issues=SimpleNamespace(list=AsyncMock(return_value=[]), get=AsyncMock()),
            releases=SimpleNamespace(list=AsyncMock(return_value=[])),
        ),
        notifier=SimpleNamespace(configure=AsyncMock()),
    )


async def test_group_registers_all_commands():
    group = GithubGroup()
    for source in (repos_cmd, commits_cmd, pr_cmd, issues_cmd, releases_cmd):
        source.setup(None, group)

    names = {command.name for command in group.commands}
    assert names == {
        "connect",
        "disconnect",
        "repos",
        "repository",
        "activity",
        "config",
        "commits",
        "prs",
        "pr",
        "issues",
        "issue",
        "releases",
    }
    assert next(command for command in group.commands if command.name == "connect").checks


async def test_connect_and_repos(gh_interaction, module):
    interaction = gh_interaction(module=module)

    await repos_cmd.connect.callback(interaction, "a/b")
    module.services.repositories.connect.assert_awaited_once_with(100, "a", "b", None)
    assert "connected" in interaction.response.send_message.await_args.kwargs["embed"].title.lower()

    await repos_cmd.repos.callback(interaction)
    assert interaction.response.send_message.await_args.kwargs["view"] is not None


async def test_connect_rejects_bad_slug(gh_interaction, module):
    interaction = gh_interaction(module=module)
    await repos_cmd.connect.callback(interaction, "invalid")
    assert "Invalid repository" in interaction.response.send_message.await_args.kwargs["embed"].title


async def test_commits_and_releases(gh_interaction, module):
    interaction = gh_interaction(module=module)
    await commits_cmd.commits.callback(interaction, "a/b")
    module.services.repositories.commits.assert_awaited_once()
    await releases_cmd.releases.callback(interaction, "a/b")
    module.services.releases.list.assert_awaited_once()


async def test_config_updates_notifications(gh_interaction, module):
    interaction = gh_interaction(module=module)
    await repos_cmd.config.callback(
        interaction, channel=SimpleNamespace(id=55), events="push,release", mention_role=9
    )
    kwargs = module.notifier.configure.await_args.kwargs
    assert kwargs["channel_id"] == 55
    assert kwargs["enabled_events"] == {"push", "release"}
    assert kwargs["mention_role_id"] == 9


async def test_config_rejects_unknown_events(gh_interaction, module):
    interaction = gh_interaction(module=module)
    await repos_cmd.config.callback(interaction, events="nope")
    assert "Unknown event types" in interaction.response.send_message.await_args.kwargs["embed"].title
    module.notifier.configure.assert_not_awaited()


async def test_extension_registers_group_on_bot():
    bot = KhawHomBot(settings=Settings())
    await bot.load_extension("khawhom_github")
    commands = {command.name: command for command in bot.tree.get_commands()}
    assert "github" in commands
    assert len(commands["github"].commands) == 12
    await bot.github.close()
