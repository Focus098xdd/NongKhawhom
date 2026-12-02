"""Web dashboard for Khawhom."""

from .app import create_dashboard_app
from .server import DashboardServer

__all__ = ["create_dashboard_app", "DashboardServer"]
