"""Application configuration for Khawhom Core.

Values are read from ``KHAWHOM_*`` environment variables or an optional
``.env`` file. The bot token is stored as a ``SecretStr`` so it cannot be
leaked through logs, ``repr``, or error messages.
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Annotated, Any, Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

DEFAULT_EXTENSIONS: tuple[str, ...] = (
    "core.events.guild",
    "core.events.member",
    "core.commands.help",
    "core.commands.system",
)


class ConfigurationError(RuntimeError):
    """Raised when the application is missing required configuration."""


class Settings(BaseSettings):
    """Runtime settings for Khawhom.

    Every field can be overridden with an environment variable prefixed by
    ``KHAWHOM_``, for example ``KHAWHOM_DISCORD_TOKEN`` or
    ``KHAWHOM_LOG_LEVEL=DEBUG``.
    """

    model_config = SettingsConfigDict(
        env_prefix="KHAWHOM_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    discord_token: SecretStr = SecretStr("")
    command_prefix: str = "/"
    enable_message_content: bool = False
    log_level: LogLevel = "INFO"
    log_file: str | None = None
    activity_name: str | None = None
    owner_ids: Annotated[frozenset[int], NoDecode] = frozenset()
    developer_ids: Annotated[frozenset[int], NoDecode] = frozenset()
    sync_guild_ids: Annotated[tuple[int, ...], NoDecode] = ()
    initial_extensions: Annotated[tuple[str, ...], NoDecode] = DEFAULT_EXTENSIONS

    dashboard_enabled: bool = True
    dashboard_host: str = "127.0.0.1"
    dashboard_port: int = 8080
    dashboard_token: SecretStr = SecretStr("")

    @field_validator(
        "owner_ids", "developer_ids", "sync_guild_ids", "initial_extensions", mode="before"
    )
    @classmethod
    def _split_lists(cls, value: Any) -> Any:
        """Accept comma-separated environment values as well as JSON arrays."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                return tuple(parsed) if isinstance(parsed, list) else parsed
            return tuple(part.strip() for part in stripped.split(",") if part.strip())
        return value

    @property
    def token(self) -> str:
        """Return the raw Discord token.

        Prefer passing this directly to :meth:`KhawhomBot.run` rather than
        storing it in another object.
        """
        return self.discord_token.get_secret_value()

    @property
    def dashboard_secret(self) -> str:
        """Return the dashboard access token, or an empty string when open."""
        return self.dashboard_token.get_secret_value()

    def public_dict(self) -> dict[str, Any]:
        """Return settings with the token masked, safe for logging."""
        data = self.model_dump()
        data["discord_token"] = "***" if self.token else ""
        data["dashboard_token"] = "***" if self.dashboard_secret else ""
        return data


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()


def reload_settings() -> Settings:
    """Discard and rebuild the cached settings instance."""
    get_settings.cache_clear()
    return get_settings()
