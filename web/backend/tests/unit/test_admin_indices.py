"""
Tests for the admin view of what users are building.
"""

from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

from app.models.index import Index, IndexComponent

URL = "/api/v1/admin/indices"


@pytest_asyncio.fixture
async def indices(db_session, test_user):
    """One index per outcome, plus a build whose worker died."""
    now = datetime.now(timezone.utc)

    def make(name, status, minutes_ago, **extra):
        when = now - timedelta(minutes=minutes_ago)
        index = Index(
            owner_id=test_user.id,
            name=name,
            identifier=name.upper(),
            base_date=now,
            status=status,
            created_at=when,
            updated_at=when,
            **extra,
        )
        db_session.add(index)
        return index

    good = make("good", "active", 1)
    make("bad", "error", 2, error_message="No companies matched.", generation_prompt="EU quantum")
    make("running", "building", 3)
    make("stalled", "building", 90)
    make("blank", "draft", 5)
    await db_session.flush()
    db_session.add(IndexComponent(index_id=good.id, ticker="AAPL", weight=1.0))
    await db_session.commit()


@pytest.mark.asyncio
async def test_each_outcome_is_reported(client, admin_auth_headers, indices, test_user):
    body = (await client.get(URL, headers=admin_auth_headers)).json()

    assert body["total"] == 5
    assert body["counts"] == {"created": 1, "failed": 2, "building": 1, "empty": 1}
    rows = {row["name"]: row for row in body["items"]}
    assert list(rows) == ["good", "bad", "running", "blank", "stalled"]
    assert rows["good"]["outcome"] == "created"
    assert rows["good"]["companies"] == 1
    assert rows["good"]["owner_email"] == test_user.email
    assert rows["bad"]["error"] == "No companies matched."
    assert rows["bad"]["method"] == "ai"
    assert rows["bad"]["generation_prompt"] == "EU quantum"
    assert rows["stalled"]["outcome"] == "failed"
    assert rows["stalled"]["error"] == "The build was interrupted."
    assert rows["blank"]["outcome"] == "empty"


@pytest.mark.asyncio
async def test_filter_search_and_paging(client, admin_auth_headers, indices):
    async def get(**params):
        return (await client.get(URL, headers=admin_auth_headers, params=params)).json()

    failed = await get(outcome="failed", limit=1)
    assert failed["total"] == 2
    assert [row["name"] for row in failed["items"]] == ["bad"]
    assert [r["name"] for r in (await get(outcome="failed", skip=1))["items"]] == ["stalled"]
    assert [r["name"] for r in (await get(search="quantum"))["items"]] == ["bad"]
    # A wildcard is searched for literally.
    assert (await get(search="%"))["total"] == 0


@pytest.mark.asyncio
async def test_only_admins_can_see_it(client, auth_headers, indices):
    assert (await client.get(URL, headers=auth_headers)).status_code == 403
    assert (await client.get(URL)).status_code == 401
