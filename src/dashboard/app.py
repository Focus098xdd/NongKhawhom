"""FastAPI application for the Khawhom web dashboard."""

from __future__ import annotations

import hmac
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.config import Settings
from core.logger import get_logger
from khawhom_github.models.repository import DEFAULT_EVENTS, NotificationConfig

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_ACTIVITY = 200


class NotificationPatch(BaseModel):
    """Editable notification fields for one guild."""

    channel_id: int | None = None
    enabled_events: list[str] | None = None
    mention_role_id: int | None = None
    mention_user_ids: list[int] | None = None
    format: str | None = None


class ConnectRequest(BaseModel):
    """A repository to connect to a guild."""

    repository: str
    installation_id: int | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime | None) -> datetime:
    if value is None:
        return _now()
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _bot_payload(bot: Any) -> dict[str, Any]:
    user = getattr(bot, "user", None)
    name = getattr(user, "display_name", None) or getattr(user, "name", None) or "Khawhom"
    avatar = getattr(getattr(user, "display_avatar", None), "url", None)

    try:
        online = bool(bot.is_ready())
    except Exception:
        online = bool(getattr(bot, "is_closed", lambda: False)() is False and user)

    return {
        "name": name,
        "username": getattr(user, "name", None),
        "id": str(getattr(user, "id", "")) or None,
        "avatar": str(avatar) if avatar else None,
        "online": online,
    }


def _guilds(bot: Any) -> list[Any]:
    guilds = list(getattr(bot, "guilds", ()) or ())
    return sorted(guilds, key=lambda guild: (getattr(guild, "name", "") or "").lower())


def _guild_icon(guild: Any) -> str | None:
    icon = getattr(guild, "icon", None)
    url = getattr(icon, "url", None) if icon is not None else None
    return str(url) if url else None


def _guild_name(guild: Any) -> str:
    return getattr(guild, "name", None) or f"Guild {getattr(guild, 'id', '')}"


def _settings_dict(settings: Settings) -> dict[str, Any]:
    return settings.public_dict()


def _github(bot: Any) -> Any:
    return getattr(bot, "github", None)


def _repo_payload(repository: Any, guild_names: dict[int, str]) -> dict[str, Any]:
    guild_id = getattr(repository, "guild_id", 0)
    return {
        "guild_id": str(guild_id),
        "guild_name": guild_names.get(guild_id, f"Guild {guild_id}"),
        "slug": getattr(repository, "slug", ""),
        "owner": getattr(repository, "owner", ""),
        "name": getattr(repository, "name", ""),
        "full_name": getattr(repository, "full_name", ""),
        "html_url": getattr(repository, "html_url", ""),
        "default_branch": getattr(repository, "default_branch", ""),
        "description": getattr(repository, "description", None),
        "private": bool(getattr(repository, "private", False)),
        "installation_id": getattr(repository, "installation_id", 0),
    }


def _event_payload(event: Any, guild_names: dict[int, str]) -> dict[str, Any]:
    guild_id = getattr(event, "guild_id", 0)
    timestamp = getattr(event, "timestamp", None)
    return {
        "guild_id": str(guild_id),
        "guild_name": guild_names.get(guild_id, f"Guild {guild_id}"),
        "repository": getattr(event, "repository", ""),
        "event_type": getattr(event, "event_type", ""),
        "message": getattr(event, "message", ""),
        "url": getattr(event, "url", ""),
        "timestamp": timestamp.isoformat() if timestamp else None,
    }


def _config_payload(config: NotificationConfig) -> dict[str, Any]:
    return {
        "guild_id": str(config.guild_id),
        "channel_id": str(config.channel_id) if config.channel_id else None,
        "enabled_events": sorted(config.enabled_events),
        "mention_role_id": str(config.mention_role_id) if config.mention_role_id else None,
        "mention_user_ids": [str(user_id) for user_id in sorted(config.mention_user_ids)],
        "format": config.format,
    }


async def _repositories(bot: Any) -> list[Any]:
    module = _github(bot)
    if module is None:
        return []
    return await module.store.all_repositories()


async def _guild_ids(bot: Any) -> list[int]:
    ids = {getattr(guild, "id", 0) for guild in _guilds(bot)}
    for repository in await _repositories(bot):
        ids.add(getattr(repository, "guild_id", 0))
    ids.discard(0)
    return sorted(ids)


async def _collect_events(
    bot: Any,
    guild_ids: Iterable[int],
    *,
    limit: int = 40,
    repository: str | None = None,
) -> list[Any]:
    module = _github(bot)
    if module is None:
        return []
    events: list[Any] = []
    for guild_id in guild_ids:
        events.extend(
            await module.store.list_events(
                guild_id, limit=limit, repository=repository
            )
        )
    events.sort(key=lambda event: _as_utc(getattr(event, "timestamp", None)))
    return events[-limit:]


def _activity_series(events: Iterable[Any], days: int = 7) -> list[dict[str, Any]]:
    today = _now().date()
    counts = {
        today - timedelta(days=offset): 0 for offset in range(days - 1, -1, -1)
    }
    for event in events:
        day = _as_utc(getattr(event, "timestamp", None)).date()
        if day in counts:
            counts[day] += 1
    return [
        {"date": day.isoformat(), "label": day.strftime("%a"), "count": count}
        for day, count in counts.items()
    ]


def _event_type_counts(events: Iterable[Any]) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for event in events:
        event_type = getattr(event, "event_type", "unknown")
        counts[event_type] = counts.get(event_type, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [{"type": event_type, "count": count} for event_type, count in ranked]


def _github_payload(bot: Any, repositories: list[Any], guild_names: dict[int, str]) -> dict[str, Any]:
    module = _github(bot)
    if module is None:
        return {"available": False}
    settings = module.settings
    poller = getattr(module, "poller", None)
    return {
        "available": True,
        "enabled": settings.enabled,
        "configured": settings.is_configured,
        "auth_mode": settings.auth_mode,
        "delivery": (
            "webhook"
            if settings.has_webhook_secret
            else "polling"
            if poller is not None
            else "off"
        ),
        "webhook": {
            "path": settings.webhook_path,
            "host": settings.webhook_host,
            "port": settings.webhook_port,
            "running": getattr(module, "server", None) is not None,
        },
        "polling": {
            "running": poller is not None,
            "interval": settings.poll_interval,
        },
        "storage": type(module.store).__name__,
        "default_channel_id": (
            str(settings.default_channel_id) if settings.default_channel_id else None
        ),
        "installation_guilds": {
            str(key): str(value) for key, value in settings.installation_guilds.items()
        },
        "repositories": [
            _repo_payload(repository, guild_names) for repository in repositories
        ],
    }


def _authorize(settings: Settings):
    def dependency(request: Request) -> None:
        secret = settings.dashboard_secret
        if not secret:
            return
        header = request.headers.get("authorization", "")
        expected = f"Bearer {secret}"
        if not hmac.compare_digest(header, expected):
            raise HTTPException(
                status_code=401,
                detail="Dashboard token required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    return dependency


def create_dashboard_app(
    bot: Any,
    *,
    settings: Settings | None = None,
    log: Any = None,
) -> FastAPI:
    """Build the dashboard app around an existing bot instance."""
    resolved_settings = settings if settings is not None else getattr(bot, "settings", None)
    if resolved_settings is None:
        resolved_settings = Settings()
    logger = log if log is not None else getattr(bot, "log", None) or get_logger()

    app = FastAPI(
        title="Khawhom Dashboard",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.bot = bot
    app.state.settings = resolved_settings
    app.state.started_at = _now()
    authorize = _authorize(resolved_settings)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok", "name": "Khawhom", "time": _now().isoformat()}

    @app.get("/api/status", dependencies=[Depends(authorize)])
    async def status() -> dict[str, Any]:
        repositories = await _repositories(bot)
        payload = _bot_payload(bot)
        payload["guild_count"] = len(_guilds(bot))
        payload["repository_count"] = len(repositories)
        return payload

    @app.get("/api/github", dependencies=[Depends(authorize)])
    async def github() -> dict[str, Any]:
        repositories = await _repositories(bot)
        guild_names = {
            getattr(guild, "id", 0): _guild_name(guild) for guild in _guilds(bot)
        }
        for repository in repositories:
            guild_id = getattr(repository, "guild_id", 0)
            guild_names.setdefault(guild_id, f"Guild {guild_id}")
        return _github_payload(bot, repositories, guild_names)

    @app.get("/api/overview", dependencies=[Depends(authorize)])
    async def overview() -> dict[str, Any]:
        guilds = _guilds(bot)
        repositories = await _repositories(bot)
        guild_names = {getattr(guild, "id", 0): _guild_name(guild) for guild in guilds}
        for repository in repositories:
            guild_id = getattr(repository, "guild_id", 0)
            guild_names.setdefault(guild_id, f"Guild {guild_id}")

        events = await _collect_events(bot, await _guild_ids(bot), limit=MAX_ACTIVITY)
        module = _github(bot)
        extensions = []
        if getattr(bot, "modules", None) is not None:
            extensions = list(bot.modules.loaded_names())

        uptime = (_now() - app.state.started_at).total_seconds()
        payload = _bot_payload(bot)
        payload["latency_ms"] = round(float(getattr(bot, "latency", 0.0)) * 1000)
        payload["uptime_seconds"] = int(uptime)
        payload["guild_count"] = len(guilds)
        payload["extensions"] = extensions
        payload["repository_count"] = len(repositories)

        return {
            "bot": payload,
            "github": _github_payload(bot, repositories, guild_names),
            "activity": {
                "series": _activity_series(events),
                "events": [
                    _event_payload(event, guild_names) for event in reversed(events[-12:])
                ],
                "types": _event_type_counts(events),
            },
            "module_available": module is not None,
            "updated_at": _now().isoformat(),
        }

    @app.get("/api/config", dependencies=[Depends(authorize)])
    async def config() -> dict[str, Any]:
        module = _github(bot)
        return {
            "core": _settings_dict(resolved_settings),
            "dashboard": {
                "enabled": resolved_settings.dashboard_enabled,
                "host": resolved_settings.dashboard_host,
                "port": resolved_settings.dashboard_port,
                "auth_required": bool(resolved_settings.dashboard_secret),
            },
            "github": module.settings.public_dict() if module is not None else None,
            "environment_prefix": "KHAWHOM_",
        }

    @app.get("/api/guilds", dependencies=[Depends(authorize)])
    async def guilds() -> list[dict[str, Any]]:
        module = _github(bot)
        repositories = await _repositories(bot)
        payload: list[dict[str, Any]] = []
        for guild in _guilds(bot):
            guild_id = getattr(guild, "id", 0)
            notification = (
                await module.store.get_notification_config(guild_id)
                if module is not None
                else NotificationConfig(guild_id=guild_id)
            )
            payload.append(
                {
                    "id": str(guild_id),
                    "name": _guild_name(guild),
                    "member_count": getattr(guild, "member_count", 0),
                    "icon": _guild_icon(guild),
                    "notifications": _config_payload(notification),
                    "repository_count": sum(
                        1
                        for repository in repositories
                        if getattr(repository, "guild_id", 0) == guild_id
                    ),
                }
            )
        return payload

    @app.get("/api/repositories", dependencies=[Depends(authorize)])
    async def repositories() -> list[dict[str, Any]]:
        guild_names = {getattr(guild, "id", 0): _guild_name(guild) for guild in _guilds(bot)}
        records = await _repositories(bot)
        for repository in records:
            guild_id = getattr(repository, "guild_id", 0)
            guild_names.setdefault(guild_id, f"Guild {guild_id}")
        return [_repo_payload(repository, guild_names) for repository in records]

    @app.get("/api/events", dependencies=[Depends(authorize)])
    async def events(
        guild_id: int | None = None,
        repository: str | None = None,
        limit: int = Query(default=40, ge=1, le=MAX_ACTIVITY),
    ) -> list[dict[str, Any]]:
        guilds = _guilds(bot)
        guild_names = {getattr(guild, "id", 0): _guild_name(guild) for guild in guilds}
        ids = [guild_id] if guild_id is not None else await _guild_ids(bot)
        records = await _collect_events(
            bot, ids, limit=limit, repository=repository or None
        )
        return [_event_payload(event, guild_names) for event in reversed(records)]

    @app.put(
        "/api/guilds/{guild_id}/notifications",
        dependencies=[Depends(authorize)],
    )
    async def update_notifications(
        guild_id: int, patch: NotificationPatch
    ) -> dict[str, Any]:
        module = _github(bot)
        if module is None:
            raise HTTPException(status_code=503, detail="GitHub module is not loaded.")
        config = await module.store.get_notification_config(guild_id)
        fields = patch.model_fields_set
        if "channel_id" in fields:
            config.channel_id = patch.channel_id
        if "enabled_events" in fields:
            selected = set(patch.enabled_events or ())
            unknown = selected - set(DEFAULT_EVENTS)
            if unknown:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unknown event types: {', '.join(sorted(unknown))}",
                )
            config.enabled_events = selected
        if "mention_role_id" in fields:
            config.mention_role_id = patch.mention_role_id
        if "mention_user_ids" in fields:
            config.mention_user_ids = set(patch.mention_user_ids or ())
        if "format" in fields:
            if patch.format not in {None, "embed", "text"}:
                raise HTTPException(status_code=400, detail="Invalid notification format.")
            config.format = patch.format or "embed"
        await module.store.save_notification_config(config)
        logger.info("dashboard.notifications_updated guild={}", guild_id)
        return _config_payload(config)

    @app.post(
        "/api/guilds/{guild_id}/repositories",
        dependencies=[Depends(authorize)],
    )
    async def connect_repository(guild_id: int, body: ConnectRequest) -> dict[str, Any]:
        module = _github(bot)
        if module is None:
            raise HTTPException(status_code=503, detail="GitHub module is not loaded.")
        if "/" not in body.repository:
            raise HTTPException(status_code=400, detail="Use owner/name format.")
        owner, name = body.repository.split("/", 1)
        try:
            repository = await module.services.repositories.connect(
                guild_id,
                owner,
                name,
                body.installation_id,
                fetch=True,
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        guild_names = {
            getattr(guild, "id", 0): _guild_name(guild) for guild in _guilds(bot)
        }
        guild_names.setdefault(guild_id, f"Guild {guild_id}")
        logger.info("dashboard.repository_connected guild={} slug={}", guild_id, repository.slug)
        return _repo_payload(repository, guild_names)

    @app.delete(
        "/api/guilds/{guild_id}/repositories/{owner}/{name}",
        dependencies=[Depends(authorize)],
    )
    async def disconnect_repository(
        guild_id: int, owner: str, name: str
    ) -> dict[str, Any]:
        module = _github(bot)
        if module is None:
            raise HTTPException(status_code=503, detail="GitHub module is not loaded.")
        removed = await module.services.repositories.disconnect(
            guild_id, f"{owner}/{name}"
        )
        if not removed:
            raise HTTPException(status_code=404, detail="Repository is not connected.")
        logger.info("dashboard.repository_disconnected guild={} slug={}", guild_id, f"{owner}/{name}")
        return {"status": "removed"}

    return app
