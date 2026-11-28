"""GitHub App authentication and API client access."""

from __future__ import annotations

import asyncio
from typing import Any

from github import Auth, Github, GithubIntegration

from core.logger import get_logger

from .config import GitHubSettings


class GitHubClientError(RuntimeError):
    """Raised when GitHub API access cannot be established."""


class GitHubAppClient:
    """Create installation-scoped GitHub API clients on demand.

    Two auth modes are supported:

    * ``token`` — a personal access token or OAuth user token. No App ID or
      installation ID is needed; every guild uses the same token.
    * ``app`` — GitHub App authentication with installation-scoped clients.

    PyGithub's blocking API calls are executed in a thread so they never block
    the Discord event loop.
    """

    def __init__(self, settings: GitHubSettings, *, log: Any = None) -> None:
        self.settings = settings
        self.log = log if log is not None else get_logger()
        self._auth: Any = None
        self._integration: GithubIntegration | None = None
        self._clients: dict[int, Github] = {}
        self._token_client: Github | None = None

    @property
    def auth_mode(self) -> str:
        """Return the configured auth mode."""
        return self.settings.auth_mode

    @property
    def is_token_mode(self) -> bool:
        """Whether token auth is in use."""
        return self.auth_mode == "token"

    @property
    def is_configured(self) -> bool:
        """Whether any credentials are present."""
        return self.settings.is_configured

    def _ensure_token_client(self) -> Github:
        if self._token_client is None:
            try:
                self._token_client = Github(
                    auth=Auth.Token(self.settings.token_value),
                    timeout=int(self.settings.request_timeout),
                )
            except Exception as exc:
                raise GitHubClientError(f"Invalid GitHub token: {exc}") from exc
        return self._token_client

    def _ensure_integration(self) -> GithubIntegration:
        if self.auth_mode != "app":
            raise GitHubClientError(
                "GitHub App is not configured (set GITHUB_APP_ID and GITHUB_PRIVATE_KEY)."
            )
        if self._integration is None:
            try:
                self._auth = Auth.AppAuth(
                    self.settings.app_id,
                    self.settings.private_key_value,
                )
                self._integration = GithubIntegration(
                    auth=self._auth,
                    timeout=int(self.settings.request_timeout),
                )
            except Exception as exc:
                raise GitHubClientError(f"Invalid GitHub App credentials: {exc}") from exc
        return self._integration

    async def installations(self) -> list[dict[str, Any]]:
        """List GitHub App installations (token mode returns one synthetic entry)."""
        if self.is_token_mode:
            return [{"installation_id": 0, "account_login": None, "suspended": False}]
        integration = self._ensure_integration()

        def fetch() -> list[dict[str, Any]]:
            return [
                {
                    "installation_id": installation.id,
                    "account_login": getattr(
                        getattr(installation, "account", None), "login", None
                    ),
                    "suspended": getattr(installation, "suspended_at", None) is not None,
                }
                for installation in integration.get_installations()
            ]

        try:
            return await asyncio.to_thread(fetch)
        except Exception as exc:
            self.log.error("github.installations_failed error={}", exc)
            raise GitHubClientError(f"Could not list installations: {exc}") from exc

    async def installation_token(self, installation_id: int) -> str:
        """Return a valid access token (never logged)."""
        if self.is_token_mode:
            return self.settings.token_value
        self._ensure_integration()
        try:
            auth = await asyncio.to_thread(
                self._auth.get_installation_auth, installation_id
            )
            return await asyncio.to_thread(lambda: auth.token)
        except Exception as exc:
            self.log.error(
                "github.token_failed installation={} error={}", installation_id, exc
            )
            raise GitHubClientError(
                f"Could not obtain token for installation {installation_id}"
            ) from exc

    async def github_for_installation(self, installation_id: int) -> Github:
        """Return a cached ``Github`` client for an installation or the token."""
        if self.is_token_mode:
            return self._ensure_token_client()
        client = self._clients.get(installation_id)
        if client is not None:
            return client
        integration = self._ensure_integration()
        try:
            client = await asyncio.to_thread(
                integration.get_github_for_installation, installation_id
            )
        except Exception as exc:
            self.log.error(
                "github.client_failed installation={} error={}", installation_id, exc
            )
            raise GitHubClientError(
                f"Could not authenticate installation {installation_id}"
            ) from exc
        self._clients[installation_id] = client
        return client

    async def close(self) -> None:
        """Close all cached API clients."""
        for client in self._clients.values():
            await asyncio.to_thread(client.close)
        self._clients.clear()
        if self._token_client is not None:
            await asyncio.to_thread(self._token_client.close)
            self._token_client = None
        self._integration = None
        self._auth = None
