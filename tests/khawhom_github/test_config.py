"""GitHub configuration tests."""

from khawhom_github.config import GitHubSettings


def test_secret_credentials_are_masked(gh_settings):
    assert gh_settings.is_configured
    assert gh_settings.has_webhook_secret
    assert "test-webhook-secret" not in str(gh_settings.public_dict())
    assert gh_settings.public_dict()["webhook_secret"] == "***"
    assert gh_settings.public_dict()["private_key"] == "***"


def test_installation_mapping_from_comma_separated_env(monkeypatch):
    monkeypatch.setenv("GITHUB_INSTALLATION_GUILDS", "1:100, 2:200")
    settings = GitHubSettings()
    assert settings.installation_guilds == {1: 100, 2: 200}


def test_installation_mapping_from_json(monkeypatch):
    monkeypatch.setenv("KHOMHOM_GITHUB_INSTALLATION_GUILDS", '{"5": 500}')
    settings = GitHubSettings()
    assert settings.installation_guilds == {5: 500}


def test_unconfigured_defaults():
    settings = GitHubSettings(_env_file=None)
    assert not settings.is_configured
    assert not settings.has_webhook_secret
    assert settings.webhook_path == "/webhooks/github"
