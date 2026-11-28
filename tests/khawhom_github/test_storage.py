"""Storage backend tests."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from khawhom_github.models.repository import (
    ActivityEvent,
    Installation,
    NotificationConfig,
    Repository,
    UserLink,
)
from khawhom_github.storage import MemoryStore, SqlAlchemyStore


@pytest.fixture(params=["memory", "sqlite"])
async def any_store(request):
    """Run the same behaviour against both storage backends."""
    if request.param == "memory":
        store = MemoryStore()
    else:
        store = SqlAlchemyStore("sqlite+aiosqlite:///:memory:")
        await store.initialize()
    yield store
    if isinstance(store, SqlAlchemyStore):
        await store.close()


async def test_installations_and_repositories(any_store):
    await any_store.upsert_installation(Installation(installation_id=1, guild_id=100))
    assert await any_store.get_installation(1) is not None
    assert [item.installation_id for item in await any_store.installations_for_guild(100)] == [1]

    repository = Repository(
        guild_id=100,
        installation_id=1,
        owner="a",
        name="b",
        full_name="a/b",
        html_url="https://github.com/a/b",
    )
    await any_store.add_repository(repository)
    assert await any_store.get_repository(100, "a/b") is not None
    assert [repo.slug for repo in await any_store.list_repositories(100)] == ["a/b"]
    assert await any_store.all_repositories()

    assert await any_store.remove_repository(100, "a/b") is True
    assert await any_store.remove_repository(100, "a/b") is False


async def test_deliveries_are_idempotent(any_store):
    assert await any_store.record_delivery("d1", "push", "a/b", 1) is True
    assert await any_store.record_delivery("d1", "push", "a/b", 1) is False


async def test_notification_config_roundtrip(any_store):
    config = NotificationConfig(
        guild_id=100,
        channel_id=555,
        enabled_events={"push", "release"},
        mention_role_id=9,
        mention_user_ids={1, 2},
    )
    await any_store.save_notification_config(config)
    loaded = await any_store.get_notification_config(100)
    assert loaded.channel_id == 555
    assert loaded.enabled_events == {"push", "release"}
    assert loaded.mention_user_ids == {1, 2}
    assert loaded.allows("push")
    assert not loaded.allows("issues")

    default = await any_store.get_notification_config(999)
    assert default.channel_id is None


async def test_events_and_user_links(any_store):
    await any_store.record_event(
        ActivityEvent(
            guild_id=100,
            repository="a/b",
            event_type="push",
            message="commit",
            timestamp=datetime.now(timezone.utc),
        )
    )
    events = await any_store.list_events(100, repository="a/b")
    assert len(events) == 1
    assert events[0].message == "commit"
    assert await any_store.list_events(100, repository="other") == []

    await any_store.link_user(UserLink(guild_id=100, discord_id=1, github_login="focus"))
    link = await any_store.get_user_link(100, 1)
    assert link is not None and link.github_login == "focus"


async def test_sqlalchemy_normalizes_aware_datetimes():
    store = SqlAlchemyStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime.now(timezone.utc)

    await store.add_repository(
        Repository(
            guild_id=100,
            installation_id=0,
            owner="a",
            name="b",
            created_at=now,
        )
    )
    await store.record_event(
        ActivityEvent(
            guild_id=100,
            repository="a/b",
            event_type="push",
            message="commit",
            timestamp=now,
        )
    )

    repository = await store.get_repository(100, "a/b")
    event = (await store.list_events(100))[0]
    assert repository.created_at.tzinfo is None
    assert event.timestamp.tzinfo is None
    await store.close()


async def test_sqlalchemy_creates_named_tables():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    store = SqlAlchemyStore("sqlite+aiosqlite:///:memory:", engine=engine)
    await store.initialize()
    from sqlalchemy import inspect

    async with engine.connect() as connection:
        names = await connection.run_sync(
            lambda sync: inspect(sync).get_table_names()
        )
    assert {
        "github_installations",
        "github_repositories",
        "github_links",
        "github_webhook_events",
        "github_notifications",
        "github_events",
    } <= set(names)
    await store.close()
