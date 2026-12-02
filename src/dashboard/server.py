"""Background uvicorn server for the Khawhom dashboard."""

from __future__ import annotations

import asyncio
from typing import Any

from core.logger import get_logger


class DashboardServer:
    """Run the dashboard app on the bot's event loop."""

    def __init__(self, app: Any, settings: Any, *, log: Any = None) -> None:
        self.app = app
        self.settings = settings
        self.log = log if log is not None else get_logger()
        self._server: Any = None
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        """Start serving without blocking the bot."""
        if self._task is not None:
            return
        import uvicorn

        config = uvicorn.Config(
            self.app,
            host=self.settings.dashboard_host,
            port=self.settings.dashboard_port,
            log_level="warning",
            access_log=False,
        )
        self._server = uvicorn.Server(config)
        self._task = asyncio.create_task(self._server.serve())
        for _ in range(40):
            if getattr(self._server, "started", False):
                break
            if self._task.done():
                break
            await asyncio.sleep(0.05)
        if getattr(self._server, "started", False):
            self.log.info(
                "dashboard.started host={} port={}",
                self.settings.dashboard_host,
                self.settings.dashboard_port,
            )
        else:
            self.log.warning(
                "dashboard.start_failed host={} port={} (is the port in use?)",
                self.settings.dashboard_host,
                self.settings.dashboard_port,
            )

    async def stop(self) -> None:
        """Stop the background server."""
        if self._server is not None:
            self._server.should_exit = True
        if self._task is not None:
            try:
                await self._task
            finally:
                self._task = None
        self.log.info("dashboard.stopped")
