"""GitHub service layer tests."""

import pytest

from khawhom_github.services import (
    GitHubServices,
    RepositoryError,
    RepositoryNotFound,
)
from khawhom_github.models.repository import Installation


@pytest.fixture
def services(gh_settings, store, fake_client, log):
    """Services backed by in-memory storage and a fake API client."""
    return GitHubServices(fake_client, store, gh_settings, log=log)


async def test_connect_list_get_and_disconnect(services, store, fake_client):
    await services.repositories.register_installation(1, 100)
    repository = await services.repositories.connect(100, "a", "b")

    assert repository.slug == "a/b"
    assert repository.installation_id == 1
    assert fake_client.calls == [1]
    assert [repo.slug for repo in await services.repositories.list(100)] == ["a/b"]
    assert (await services.repositories.get(100, "a/b")).slug == "a/b"

    assert await services.repositories.disconnect(100, "a/b") is True
    with pytest.raises(RepositoryNotFound):
        await services.repositories.get(100, "a/b")


async def test_connect_without_installation_fails(store, fake_client, log):
    from khawhom_github.config import GitHubSettings

    bare = GitHubSettings(_env_file=None)
    bare_services = GitHubServices(fake_client, store, bare, log=log)
    with pytest.raises(RepositoryError):
        await bare_services.repositories.connect(100, "a", "b")


async def test_commits_contributors_and_info(services, store):
    await services.repositories.connect(100, "a", "b", installation_id=1, fetch=False)
    commits = await services.repositories.commits(100, "a/b")
    assert len(commits) == 2
    assert commits[0].sha == "abcdef1"
    assert commits[0].message == "first"

    contributors = await services.repositories.contributors(100, "a/b")
    assert contributors == [{"login": "focus", "contributions": 7}]

    info = await services.repositories.info(100, "a/b")
    assert info.description == "test repo"


async def test_pull_requests_issues_and_releases(services):
    await services.repositories.connect(100, "a", "b", installation_id=1, fetch=False)

    pulls = await services.pull_requests.list(100, "a/b")
    assert pulls[0].number == 4

    pr = await services.pull_requests.get(100, "a/b", 4)
    assert pr.title == "Add feature"

    issues = await services.issues.list(100, "a/b")
    assert issues[0].labels == ["bug"]
    assert (await services.issues.get(100, "a/b", 9)).number == 9

    releases = await services.releases.list(100, "a/b")
    assert releases[0].tag_name == "v1.0.0"
    assert (await services.releases.latest(100, "a/b")).tag_name == "v1.0.0"


async def test_activity_is_recorded_on_connect(services):
    await services.repositories.connect(100, "a", "b", installation_id=1, fetch=False)
    events = await services.repositories.activity(100)
    assert events[0].event_type == "repository.connected"


async def test_user_links(services):
    from khawhom_github.models.repository import UserLink

    await services.repositories.link_user(
        UserLink(guild_id=100, discord_id=1, github_login="focus")
    )
    link = await services.repositories.get_user_link(100, 1)
    assert link.github_login == "focus"


async def test_connect_in_token_mode_without_installation(store, fake_client, log):
    from khawhom_github.config import GitHubSettings

    fake_client.is_token_mode = True
    settings = GitHubSettings(_env_file=None, token="ghp_test")
    token_services = GitHubServices(fake_client, store, settings, log=log)
    repository = await token_services.repositories.connect(100, "a", "b")
    assert repository.installation_id == 0


async def test_installation_mapping_seeds_default(services, store, gh_settings):
    await services.repositories.register_installation(
        next(iter(gh_settings.installation_guilds)), 100
    )
    assert (await store.get_installation(1)) is not None
    assert isinstance(await store.get_installation(1), Installation)
