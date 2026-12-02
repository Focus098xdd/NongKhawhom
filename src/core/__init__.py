"""Khawhom Core — shared Discord infrastructure for all Khawhom modules."""

from .bot import KhawhomBot, build_intents
from .config import ConfigurationError, Settings, get_settings, reload_settings
from .extensions import ExtensionLoadError, ExtensionManager
from .logger import bind_logger, configure_logging, get_logger
from .permissions import (
    PermissionCheckFailure,
    PermissionDenied,
    PermissionLevel,
    PermissionManager,
)
from .tools import NotificationService

__version__ = "0.1.0"

__all__ = [
    "KhawhomBot",
    "build_intents",
    "Settings",
    "get_settings",
    "reload_settings",
    "ConfigurationError",
    "ExtensionManager",
    "ExtensionLoadError",
    "PermissionManager",
    "PermissionLevel",
    "PermissionDenied",
    "PermissionCheckFailure",
    "configure_logging",
    "get_logger",
    "bind_logger",
    "NotificationService",
    "__version__",
]
