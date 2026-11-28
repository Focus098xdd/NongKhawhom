"""Shared pytest fixtures."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from core.config import reload_settings


@pytest.fixture(autouse=True)
def clean_settings_cache():
    """Keep environment-based settings tests isolated."""
    reload_settings()
    yield
    reload_settings()


@pytest.fixture
def log():
    """A logger double that records calls."""
    return MagicMock()


@pytest.fixture
def fake_interaction():
    """Return a factory for interaction doubles."""

    def make(*, user_id: int = 1, guild=None, client=None):
        response = SimpleNamespace(
            send_message=AsyncMock(),
            edit_message=AsyncMock(),
        )
        return SimpleNamespace(
            user=SimpleNamespace(id=user_id),
            guild=guild,
            client=client,
            response=response,
        )

    return make
