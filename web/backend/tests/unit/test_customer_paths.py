"""Paths a new customer takes, from the public demo to the Pro stress test."""

from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from httpx import AsyncClient
from indexforge.core.constituent import Constituent
from indexforge.data.connectors.cached import CachedConnector
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints import demo
from app.models.backtest import Backtest
from app.models.index import Index, IndexComponent
from app.models.user import User
from app.services.backtest_service import BacktestService
from app.services.market_data_service import MarketDataService
from app.services.spec_service import YahooConnector
from app.tasks import free_identifier

RULES = {
    "name": "US Large Cap",
    "identifier": "USLC",
    "base_date": "2026-01-01T00:00:00Z",
    "countries": ["US"],
    "min_market_cap": 5e9,
    "max_components": 50,
    "weighting_method": "market_cap",
    "max_weight": 0.05,
}


def rows(first: date, last: date, start=100.0, step=0.1):
    out, day, price = [], first, start
    while day <= last:
        out.append({"date": day.isoformat(), "close": price})
        day, price = day + timedelta(days=1), price + step
    return out


@pytest.fixture
def prices(monkeypatch):
    async def history(self, tickers, start_date, end_date):
        today = datetime.now(timezone.utc).date()
        listed = {"NEWCO": date(2023, 1, 1)}
        return {t: rows(max(start_date.date(), listed.get(t, date.min)), today) for t in tickers}

    monkeypatch.setattr(MarketDataService, "get_prices_for_tickers", history)


async def backtest_for(db: AsyncSession, owner: User, tickers=("AAA", "BBB")) -> Backtest:
    index = Index(
        owner_id=owner.id,
        name="Mine",
        identifier="MINE",
        base_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
        base_value=1000.0,
        weighting_method="equal_weight",
    )
    db.add(index)
    await db.flush()
    db.add_all(IndexComponent(index_id=index.id, ticker=t, weight=0.5) for t in tickers)
    backtest = Backtest(
        index_id=index.id,
        name="Run",
        start_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
        end_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
        initial_value=10_000.0,
        benchmark_ticker="SPY",
        status="pending",
    )
    db.add(backtest)
    await db.commit()
    return backtest


class TestBuilder:
    @pytest.mark.asyncio
    async def test_rules_become_a_spec_that_searches_the_market(self, client, auth_headers):
        with patch("app.tasks.build_index_from_spec_task") as task:
            r = await client.post("/api/v1/indices/build", headers=auth_headers, json=RULES)
        assert r.status_code == 201, r.text
        spec = r.json()["spec"]
        assert spec["universe"]["screen"] is True
        assert spec["universe"]["countries"] == ["United States"]
        assert spec["selection"]["top"] == 50
        assert spec["weighting"] == {"method": "market_cap", "max_weight": 0.05}
        assert r.json()["status"] == "building"
        task.delay.assert_called_once()

    @pytest.mark.asyncio
    async def test_named_companies_are_the_members(self, client, auth_headers):
        with patch("app.tasks.build_index_from_spec_task"):
            r = await client.post(
                "/api/v1/indices/build",
                headers=auth_headers,
                json={**RULES, "tickers": ["META", "AAPL", "AMZN", "NFLX", "GOOGL"]},
            )
        assert r.json()["spec"]["universe"] == {
            "tickers": ["META", "AAPL", "AMZN", "NFLX", "GOOGL"]
        }

    @pytest.mark.asyncio
    async def test_two_customers_can_use_the_same_template(
        self, client, auth_headers, admin_auth_headers
    ):
        with patch("app.tasks.build_index_from_spec_task"):
            first = await client.post("/api/v1/indices/build", headers=auth_headers, json=RULES)
            second = await client.post(
                "/api/v1/indices/build", headers=admin_auth_headers, json=RULES
            )
            again = await client.post("/api/v1/indices/build", headers=auth_headers, json=RULES)
        assert (first.status_code, second.status_code) == (201, 201)
        assert again.status_code == 400
        assert "USLC" in again.json()["detail"]

    @pytest.mark.asyncio
    async def test_changing_the_rules_rebuilds_with_them(
        self, client, auth_headers, admin_auth_headers, db_session
    ):
        with patch("app.tasks.build_index_from_spec_task") as task:
            made = await client.post("/api/v1/indices/build", headers=auth_headers, json=RULES)
            url = f"/api/v1/indices/{made.json()['id']}/build"
            changed = {**RULES, "max_components": 20, "exclude_sectors": ["energy"]}
            assert (await client.put(url, headers=auth_headers, json=changed)).status_code == 409
            index = await db_session.get(Index, made.json()["id"])
            index.status = "active"
            await db_session.commit()
            stranger = await client.put(url, headers=admin_auth_headers, json=changed)
            r = await client.put(url, headers=auth_headers, json=changed)
        assert stranger.status_code == 403
        assert r.status_code == 200, r.text
        assert r.json()["spec"]["selection"]["top"] == 20
        assert r.json()["spec"]["universe"]["exclude_sectors"] == ["Energy"]
        assert r.json()["status"] == "building"
        assert task.delay.call_count == 2

    @pytest.mark.asyncio
    async def test_a_hand_assembled_index_is_not_rebuilt(
        self, client, auth_headers, db_session, test_user
    ):
        backtest = await backtest_for(db_session, test_user)
        r = await client.put(
            f"/api/v1/indices/{backtest.index_id}/build", headers=auth_headers, json=RULES
        )
        assert r.status_code == 409

    @pytest.mark.asyncio
    async def test_an_interrupted_build_stops_showing_as_running(
        self, client, auth_headers, db_session
    ):
        with patch("app.tasks.build_index_from_spec_task"):
            made = await client.post("/api/v1/indices/build", headers=auth_headers, json=RULES)
        url = f"/api/v1/indices/{made.json()['id']}"
        assert (await client.get(url, headers=auth_headers)).json()["status"] == "building"

        await db_session.execute(
            update(Index).values(updated_at=datetime.now(timezone.utc) - timedelta(hours=1))
        )
        await db_session.commit()
        listed = (await client.get("/api/v1/indices", headers=auth_headers)).json()
        assert listed[0]["status"] == "error"
        assert (
            "interrupted" in (await client.get(url, headers=auth_headers)).json()["error_message"]
        )

    @pytest.mark.asyncio
    async def test_ai_identifiers_are_numbered_instead_of_clashing(self, db_session, test_user):
        backtest = await backtest_for(db_session, test_user)
        placeholder = Index(id="0" * 8 + "-0000-4000-8000-" + "0" * 12, owner_id=test_user.id)
        got = await db_session.run_sync(lambda s: free_identifier(s, placeholder, "MINE"))
        assert backtest.index_id and got == "MINE_2"


def test_yahoo_dividend_yields_are_read_as_percentages(monkeypatch):
    company = Constituent(ticker="KO", dividend_yield=2.28)
    monkeypatch.setattr(CachedConnector, "get_constituent_data", lambda *a: [company])
    [converted] = YahooConnector.get_constituent_data(object.__new__(YahooConnector), ["KO"])
    assert converted.dividend_yield == pytest.approx(0.0228)


class TestBacktests:
    @pytest.mark.asyncio
    async def test_a_backtest_reports_against_its_benchmark(
        self, client, auth_headers, db_session, test_user, prices
    ):
        backtest = await backtest_for(db_session, test_user)
        await BacktestService(db_session).run_backtest(backtest.id)
        data = (await client.get(f"/api/v1/backtests/{backtest.id}", headers=auth_headers)).json()
        assert data["status"] == "completed", data["error_message"]
        assert data["benchmark_return"] == pytest.approx(data["total_return"], abs=0.01)
        assert data["stats"]["beta"] is not None
        assert {row["year"] for row in data["monthly_returns"]} == {2024, 2025}

    @pytest.mark.asyncio
    async def test_no_prices_is_a_failure_not_an_empty_success(
        self, db_session: AsyncSession, test_user
    ):
        backtest = await backtest_for(db_session, test_user)
        await BacktestService(db_session).run_backtest(backtest.id)
        assert backtest.status == "failed"
        assert "price history" in backtest.error_message

    @pytest.mark.asyncio
    async def test_status_is_private(self, client, admin_auth_headers, db_session, test_user):
        backtest = await backtest_for(db_session, test_user)
        for path in ("status", "stress"):
            r = await client.get(
                f"/api/v1/backtests/{backtest.id}/{path}", headers=admin_auth_headers
            )
            assert r.status_code == 404


class TestStress:
    @pytest.mark.asyncio
    async def test_needs_pro(self, client, auth_headers, db_session, test_user, prices):
        backtest = await backtest_for(db_session, test_user)
        r = await client.get(f"/api/v1/backtests/{backtest.id}/stress", headers=auth_headers)
        assert r.status_code == 402
        assert r.json()["detail"]["feature"] == "stress_test"

    @pytest.mark.asyncio
    async def test_reports_each_fall_and_its_coverage(
        self, client, auth_headers, db_session, test_user, prices
    ):
        test_user.tier = "pro"
        backtest = await backtest_for(db_session, test_user, ("AAA", "NEWCO", "CCC"))
        r = await client.get(f"/api/v1/backtests/{backtest.id}/stress", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert [s["id"] for s in r.json()] == ["gfc", "q4_2018", "covid", "rates_2022"]
        for scenario in r.json():
            assert (scenario["covered"], scenario["constituents"]) == (2, 3)
            assert scenario["index_return"] > 0  # the fake prices only rise

    @pytest.mark.asyncio
    async def test_too_little_coverage_gives_no_number(
        self, client, auth_headers, db_session, test_user, prices
    ):
        test_user.tier = "pro"
        backtest = await backtest_for(db_session, test_user, ("NEWCO",))
        r = await client.get(f"/api/v1/backtests/{backtest.id}/stress", headers=auth_headers)
        assert all(s["index_return"] is None for s in r.json())


class TestDemo:
    @pytest.fixture(autouse=True)
    def empty_cache(self):
        demo._cache.clear()
        demo._baskets.clear()
        yield
        demo._cache.clear()
        demo._baskets.clear()

    @pytest.mark.asyncio
    async def test_a_visitor_can_test_their_own_tickers(self, client: AsyncClient, prices):
        r = await client.post(
            "/api/v1/demo/backtest", json={"tickers": ["aapl", " META ", "AAPL", "brk.b"]}
        )
        assert r.status_code == 200, r.text
        assert [m["ticker"] for m in r.json()["members"]] == ["AAPL", "META", "BRK-B"]
        assert r.json()["name"] == "AAPL, META and BRK-B"

    @pytest.mark.asyncio
    async def test_unknown_tickers_are_named(self, client: AsyncClient, monkeypatch):
        async def only_spy(self, tickers, *args):
            return {"SPY": [{"date": "2026-01-02", "close": 1.0}]}

        monkeypatch.setattr(MarketDataService, "get_prices_for_tickers", only_spy)
        r = await client.post("/api/v1/demo/backtest", json={"tickers": ["NOPE1"]})
        assert r.status_code == 422
        assert "NOPE1" in r.json()["detail"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("tickers", [[], ["A"] * 11, ["<script>"], [""]])
    async def test_bad_baskets_are_refused(self, client: AsyncClient, tickers):
        r = await client.post("/api/v1/demo/backtest", json={"tickers": tickers})
        assert r.status_code == 422

    @pytest.mark.asyncio
    async def test_examples_need_no_account(self, client: AsyncClient, prices):
        listing = (await client.get("/api/v1/demo/examples")).json()
        assert "faang" in [e["id"] for e in listing]
        data = (await client.get("/api/v1/demo/examples/faang")).json()
        assert len(data["members"]) == 5
        assert data["series"][0]["value"] == data["series"][0]["benchmark"] == 10_000
        assert data["caveat"]

    @pytest.mark.asyncio
    async def test_a_failure_is_reported_and_not_retried_at_once(self, client, monkeypatch):
        calls = []

        async def nothing(self, *args):
            calls.append(args)
            return {}

        monkeypatch.setattr(MarketDataService, "get_prices_for_tickers", nothing)
        for _ in range(3):
            assert (await client.get("/api/v1/demo/examples/faang")).status_code == 503
        assert len(calls) == 1

    @pytest.mark.asyncio
    async def test_unknown_example(self, client):
        assert (await client.get("/api/v1/demo/examples/nope")).status_code == 404
