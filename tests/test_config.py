"""Tests for configuration loading and secret handling."""

from core.config import ConfigurationError, Settings, get_settings, reload_settings


def test_token_is_never_exposed(monkeypatch):
    monkeypatch.setenv("KHAWHOM_DISCORD_TOKEN", "super-secret-token")
    settings = Settings()

    assert settings.token == "super-secret-token"
    assert "super-secret-token" not in repr(settings)
    assert "super-secret-token" not in str(settings.public_dict())
    assert settings.public_dict()["discord_token"] == "***"


def test_missing_token_is_empty_by_default():
    assert Settings(_env_file=None).token == ""


def test_settings_are_cached_until_reloaded(monkeypatch):
    monkeypatch.setenv("KHAWHOM_LOG_LEVEL", "DEBUG")
    reload_settings()
    first = get_settings()
    assert first is get_settings()
    assert first.log_level == "DEBUG"

    monkeypatch.setenv("KHAWHOM_LOG_LEVEL", "ERROR")
    assert get_settings().log_level == "DEBUG"
    assert reload_settings().log_level == "ERROR"


def test_comma_separated_ids(monkeypatch):
    monkeypatch.setenv("KHAWHOM_OWNER_IDS", "1,2, 3")
    monkeypatch.setenv("KHAWHOM_SYNC_GUILD_IDS", "10,20")

    settings = Settings()

    assert settings.owner_ids == frozenset({1, 2, 3})
    assert settings.sync_guild_ids == (10, 20)


def test_default_extensions_include_core():
    extensions = Settings().initial_extensions
    assert "core.commands.help" in extensions
    assert "core.commands.system" in extensions
    assert "core.events.guild" in extensions


def test_configuration_error_is_available():
    assert issubclass(ConfigurationError, RuntimeError)
