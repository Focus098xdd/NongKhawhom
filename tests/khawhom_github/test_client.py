"""GitHub App client tests (no network)."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from khawhom_github.client import GitHubAppClient, GitHubClientError
from khawhom_github.config import GitHubSettings


async def test_client_requires_credentials():
    client = GitHubAppClient(GitHubSettings(_env_file=None))
    with pytest.raises(GitHubClientError):
        await client.github_for_installation(1)
    with pytest.raises(GitHubClientError):
        await client.installation_token(1)


async def test_token_mode_ignores_installation_ids(monkeypatch):
    fake_client = SimpleNamespace(close=MagicMock())
    monkeypatch.setattr(
        "khawhom_github.client.Github", lambda **kwargs: fake_client
    )
    settings = GitHubSettings(_env_file=None, token="ghp_test")
    client = GitHubAppClient(settings)

    assert client.is_token_mode
    assert await client.github_for_installation(999) is fake_client
    assert await client.github_for_installation(1) is fake_client
    assert await client.installation_token(0) == "ghp_test"
    assert await client.installations() == [
        {"installation_id": 0, "account_login": None, "suspended": False}
    ]
    await client.close()
    fake_client.close.assert_called_once()


async def test_installations_are_listed_and_clients_cached(gh_settings, monkeypatch):
    fake_integration = MagicMock()
    fake_integration.get_installations.return_value = [
        SimpleNamespace(
            id=7,
            account=SimpleNamespace(login="focus"),
            suspended_at=None,
        )
    ]
    fake_client = SimpleNamespace(close=MagicMock())
    fake_integration.get_github_for_installation.return_value = fake_client

    monkeypatch.setattr(
        "khawhom_github.client.GithubIntegration", lambda **kwargs: fake_integration
    )
    monkeypatch.setattr(
        "khawhom_github.client.Auth.AppAuth",
        lambda app_id, key: SimpleNamespace(
            get_installation_auth=lambda installation_id: SimpleNamespace(token="secret")
        ),
    )

    client = GitHubAppClient(gh_settings)
    installations = await client.installations()
    assert installations == [
        {"installation_id": 7, "account_login": "focus", "suspended": False}
    ]
    assert await client.installation_token(7) == "secret"

    first = await client.github_for_installation(7)
    second = await client.github_for_installation(7)
    assert first is second
    assert fake_integration.get_github_for_installation.call_count == 1

    await client.close()
    fake_client.close.assert_called_once()
