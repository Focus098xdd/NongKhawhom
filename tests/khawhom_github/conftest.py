"""Fixtures for GitHub module tests."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from khawhom_github.config import GitHubSettings
from khawhom_github.storage import MemoryStore


@pytest.fixture
def gh_settings():
    """GitHub settings suitable for tests (no real credentials)."""
    return GitHubSettings(
        enabled=False,
        token="",  # keep tests independent of a real GITHUB_TOKEN in .env
        app_id=123,
        private_key="-----BEGIN PRIVATE KEY-----\ntest\n-----END PRIVATE KEY-----\n",
        webhook_secret="test-webhook-secret",
        installation_guilds={1: 100},
    )


@pytest.fixture
def store():
    """In-memory GitHub store."""
    return MemoryStore()


@pytest.fixture
def log():
    """Logger double."""
    return MagicMock()


@pytest.fixture
def fake_repo():
    """A PyGithub-like repository object."""
    user = SimpleNamespace(login="focus")
    owner = SimpleNamespace(login="a")

    def commit(sha, message):
        return SimpleNamespace(
            sha=sha,
            html_url=f"https://github.com/a/b/commit/{sha}",
            commit=SimpleNamespace(
                author=SimpleNamespace(login="focus", date=None), message=message
            ),
        )

    repo = SimpleNamespace()

    def pull():
        return SimpleNamespace(
            number=4,
            title="Add feature",
            user=user,
            state="open",
            html_url="https://github.com/a/b/pull/4",
            merged=False,
            draft=False,
            updated_at=None,
            head=SimpleNamespace(sha="abc123"),
            repository=repo,
            get_reviews=lambda: [],
        )

    issue = lambda: SimpleNamespace(
        number=9,
        title="Bug",
        user=user,
        state="open",
        html_url="https://github.com/a/b/issues/9",
        labels=[SimpleNamespace(name="bug")],
        assignees=[user],
        updated_at=None,
        pull_request=None,
    )
    release = lambda: SimpleNamespace(
        tag_name="v1.0.0",
        title="Release 1",
        author=user,
        html_url="https://github.com/a/b/releases/1",
        body="notes",
        published_at=None,
        prerelease=False,
        draft=False,
    )

    repo.owner = owner
    repo.name = "b"
    repo.full_name = "a/b"
    repo.html_url = "https://github.com/a/b"
    repo.default_branch = "main"
    repo.description = "test repo"
    repo.private = False
    repo.created_at = None
    repo.get_commits = lambda sha=None: [
        commit("abcdef1", "first\nline"),
        commit("abcdef2", "second"),
    ]
    repo.get_contributors = lambda: [SimpleNamespace(login="focus", contributions=7)]
    repo.get_pulls = lambda **kwargs: [pull()]
    repo.get_pull = lambda number: pull()
    repo.get_issues = lambda **kwargs: [issue()]
    repo.get_issue = lambda number: issue()
    repo.get_releases = lambda: [release()]
    repo.get_latest_release = lambda: release()
    repo.get_commit = lambda sha: SimpleNamespace(
        get_combined_status=lambda: SimpleNamespace(state="success")
    )
    return repo


@pytest.fixture
def fake_client(fake_repo):
    """A GitHubAppClient double returning fake_repo."""

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def github_for_installation(self, installation_id):
            self.calls.append(installation_id)
            return SimpleNamespace(get_repo=lambda slug: fake_repo)

        async def close(self):
            pass

    return FakeClient()


@pytest.fixture
def gh_interaction():
    """Factory for interaction doubles with a GitHub module attached."""

    def make(guild_id=100, user_id=1, module=None):
        return SimpleNamespace(
            guild=SimpleNamespace(id=guild_id),
            user=SimpleNamespace(id=user_id),
            client=SimpleNamespace(github=module),
            response=SimpleNamespace(
                send_message=AsyncMock(), edit_message=AsyncMock()
            ),
        )

    return make
