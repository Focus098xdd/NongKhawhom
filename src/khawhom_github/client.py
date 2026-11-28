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

    PyGithub's blocking API calls are executed in a thread so they never block
    the Discord event loop. Installation tokens are handled by PyGithub's
    ``AppInstallationAuth``, which refreshes short-lived tokens automatically.
    """

    def __init__(self, settings: GitHubSettings, *, log: Any = None) -> None:
        self.settings = settings
        self.log = log if log is not None else get_logger()
        self._auth: Any = None
        self._integration: GithubIntegration | None = None
        self._clients: dict[int, Github] = {}

    @property
    def is_configured(self) -> bool:
        """Whether App credentials are present."""
        return self.settings.is_configured

    def _ensure_integration(self) -> GithubIntegration:
        if not self.is_configured:
            raise GitHubClientError(
                "GitHub App is not configured (set GITHUB_APP_ID and GITHUB_PRIVATE_KEY)."
            )
        if self._integration is None:
            try:
                self._auth = Auth.AppAuth(
                    self.settings.app_id,
                    self.settings.private_key.get_secret_value(),
                )
                self._integration = GithubIntegration(
                    auth=self._auth,
                    timeout=int(self.settings.request_timeout),
                )
            except Exception as exc:
                raise GitHubClientError(f"Invalid GitHub App credentials: {exc}") from exc
        return self._integration

    async def installations(self) -> list[dict[str, Any]]:
        """List GitHub App installations."""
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
        """Return a valid installation access token (never logged)."""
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
        """Return a cached, installation-authenticated ``Github`` client."""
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
        self._integration = None
        self._auth = None
