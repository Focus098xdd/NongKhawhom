"""GitHub module configuration.

Environment variables follow the spec (``GITHUB_*``) and also accept the
namespaced ``KHOMHOM_GITHUB_*`` form. Credentials are kept as ``SecretStr``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class GitHubSettings(BaseSettings):
    """Settings for the GitHub integration module."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
    )

    enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("KHOMHOM_GITHUB_ENABLED", "GITHUB_ENABLED"),
    )
    token: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices(
            "KHOMHOM_GITHUB_TOKEN",
            "GITHUB_TOKEN",
            "GITHUB_ACCESS_TOKEN",
            "GITHUB_PERSONAL_ACCESS_TOKEN",
        ),
    )
    app_id: int = Field(
        default=0,
        validation_alias=AliasChoices("KHOMHOM_GITHUB_APP_ID", "GITHUB_APP_ID"),
    )
    private_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("KHOMHOM_GITHUB_PRIVATE_KEY", "GITHUB_PRIVATE_KEY"),
    )
    private_key_path: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "KHOMHOM_GITHUB_PRIVATE_KEY_PATH", "GITHUB_PRIVATE_KEY_PATH"
        ),
    )
    webhook_secret: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices(
            "KHOMHOM_GITHUB_WEBHOOK_SECRET", "GITHUB_WEBHOOK_SECRET"
        ),
    )
    database_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("KHOMHOM_DATABASE_URL", "DATABASE_URL"),
    )
    installation_guilds: Annotated[dict[int, int], NoDecode] = Field(
        default_factory=dict,
        validation_alias=AliasChoices(
            "KHOMHOM_GITHUB_INSTALLATION_GUILDS", "GITHUB_INSTALLATION_GUILDS"
        ),
    )
    default_channel_id: int | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "KHOMHOM_GITHUB_DEFAULT_CHANNEL_ID", "GITHUB_DEFAULT_CHANNEL_ID"
        ),
    )
    webhook_path: str = Field(
        default="/webhooks/github",
        validation_alias=AliasChoices(
            "KHOMHOM_GITHUB_WEBHOOK_PATH", "GITHUB_WEBHOOK_PATH"
        ),
    )
    webhook_host: str = Field(
        default="0.0.0.0",
        validation_alias=AliasChoices(
            "KHOMHOM_GITHUB_WEBHOOK_HOST", "GITHUB_WEBHOOK_HOST"
        ),
    )
    webhook_port: int = Field(
        default=8000,
        validation_alias=AliasChoices(
            "KHOMHOM_GITHUB_WEBHOOK_PORT", "GITHUB_WEBHOOK_PORT"
        ),
    )
    poll_interval: int = Field(
        default=60,
        validation_alias=AliasChoices(
            "KHOMHOM_GITHUB_POLL_INTERVAL", "GITHUB_POLL_INTERVAL"
        ),
    )
    request_timeout: float = 15.0

    @field_validator(
        "app_id", "default_channel_id", "webhook_port", "poll_interval", mode="before"
    )
    @classmethod
    def _empty_int_defaults(cls, value: Any, info: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return {
                "app_id": 0,
                "default_channel_id": None,
                "webhook_port": 8000,
                "poll_interval": 60,
            }[info.field_name]
        return value

    @field_validator("installation_guilds", mode="before")
    @classmethod
    def _parse_installations(cls, value: Any) -> Any:
        """Accept ``installation:guild,installation:guild`` or a JSON object."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return {}
            if stripped.startswith("{"):
                parsed = json.loads(stripped)
                return {int(key): int(val) for key, val in parsed.items()}
            pairs: dict[int, int] = {}
            for part in stripped.split(","):
                if ":" not in part:
                    raise ValueError(f"Invalid installation mapping: {part!r}")
                installation_id, guild_id = part.split(":", 1)
                pairs[int(installation_id.strip())] = int(guild_id.strip())
            return pairs
        return value

    @property
    def private_key_value(self) -> str:
        """Return the PEM key from a file (preferred) or the inline value."""
        if self.private_key_path:
            try:
                return Path(self.private_key_path).read_text(encoding="utf-8")
            except OSError:
                return ""
        return self.private_key.get_secret_value()

    @property
    def token_value(self) -> str:
        """Return the personal/OAuth access token."""
        return self.token.get_secret_value()

    @property
    def auth_mode(self) -> str:
        """Return ``token``, ``app``, or ``none``."""
        if self.token_value:
            return "token"
        if self.app_id and self.private_key_value:
            return "app"
        return "none"

    @property
    def is_configured(self) -> bool:
        """Whether any GitHub credentials are available."""
        return self.auth_mode != "none"

    @property
    def use_polling(self) -> bool:
        """Poll the API for notifications when no webhook secret is set."""
        return (
            self.enabled
            and self.is_configured
            and not self.has_webhook_secret
            and self.poll_interval > 0
        )

    @property
    def has_webhook_secret(self) -> bool:
        """Whether webhook signature verification can be performed."""
        return bool(self.webhook_secret.get_secret_value())

    def public_dict(self) -> dict[str, Any]:
        """Return a log-safe copy with all credentials masked."""
        data = self.model_dump()
        data["token"] = "***" if self.token_value else ""
        data["private_key"] = "***" if bool(self.private_key_value) else ""
        data["webhook_secret"] = "***" if self.has_webhook_secret else ""
        data["auth_mode"] = self.auth_mode
        return data
