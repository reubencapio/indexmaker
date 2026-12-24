"""The backtest simulation: what a customer is told their index would have done."""

import asyncio
import time
from datetime import date, timedelta

import pandas as pd
import pytest

from app.services import index_math, market_data_service, simulation
from app.services.market_data_service import MarketDataService

START = date(2024, 1, 1)


def series(*values, start=START, step=1):
    return {start + timedelta(days=i * step): float(v) for i, v in enumerate(values)}


def run(prices, **kw):
    args = {
        "market_caps": {},
        "method": "equal_weight",
        "frequency": "annual",
        "initial_value": 1000.0,
        "start": START,
        "end": START + timedelta(days=400),
    }
    return simulation.simulate(prices=prices, **{**args, **kw})


def test_equal_weight_return_is_the_average_of_its_members():
    days = run({"A": series(100, 120), "B": series(50, 50)})
    assert days[-1].cumulative_return == pytest.approx(0.10)


def test_cap_weights_use_sizes_as_of_the_day_not_todays():
    # A grew tenfold to reach today's cap of 1000, so it opened at 100 -- the
    # same size as B. Using today's caps would open with A at 91%.
    days = run(
        {"A": series(1, 10), "B": series(5, 5)},
        method="market_cap",
        market_caps={"A": 1000.0, "B": 100.0},
    )
    assert days[0].weights == pytest.approx({"A": 0.5, "B": 0.5})


def test_caps_are_scaled_from_the_latest_price_when_the_window_ends_earlier():
    days = run(
        {"A": series(1, 1, 10), "B": series(5, 5, 5)},
        method="market_cap",
        market_caps={"A": 1000.0, "B": 100.0},
        end=START + timedelta(days=1),
    )
    assert len(days) == 2
    assert days[0].weights == pytest.approx({"A": 0.5, "B": 0.5})


def test_the_weight_cap_is_applied():
    caps = {"A": 800.0, "B": 100.0, "C": 60.0, "D": 40.0}
    days = run(
        {t: series(10, 10) for t in caps}, method="market_cap", market_caps=caps, max_weight=0.4
    )
    assert max(days[0].weights.values()) == pytest.approx(0.4)
    assert sum(days[0].weights.values()) == pytest.approx(1.0)


def test_exchanges_opening_on_different_days_all_join_at_the_start():
    # Tokyo trades a day before New York. The index must not open as 100% Tokyo.
    tokyo = series(100, 100, 100)
    new_york = series(10, 10, start=START + timedelta(days=1))
    days = run({"7203.T": tokyo, "AAPL": new_york})
    assert days[0].day == START + timedelta(days=1)
    assert days[0].weights == pytest.approx({"7203.T": 0.5, "AAPL": 0.5})


def test_a_holiday_on_rebalance_day_does_not_drop_the_company():
    first, holiday, after = date(2024, 3, 28), date(2024, 4, 1), date(2024, 4, 2)
    days = run(
        {
            "US": {first: 10.0, holiday: 10.0, after: 10.0},
            "UK": {first: 20.0, after: 20.0},  # closed on Easter Monday
        },
        start=first,
        frequency="quarterly",
    )
    assert days[-1].weights == pytest.approx({"US": 0.5, "UK": 0.5})


def test_a_new_listing_joins_at_the_next_rebalance():
    days = run(
        {
            "OLD": series(*[10] * 100),
            "NEW": series(*[10] * 60, start=START + timedelta(days=40)),
        },
        frequency="quarterly",
    )
    by_day = {d.day: d.weights for d in days}
    assert by_day[date(2024, 3, 31)] == {"OLD": 1.0}
    assert by_day[date(2024, 4, 1)] == pytest.approx({"OLD": 0.5, "NEW": 0.5})


def test_a_delisted_company_is_not_bought_again():
    days = run({"LIVE": series(*[10] * 100), "GONE": series(*[10] * 30)}, frequency="quarterly")
    assert days[-1].weights == {"LIVE": 1.0}


def test_benchmark_is_rebased_and_carried_over_its_holidays():
    benchmark = {START: 400.0, START + timedelta(days=2): 440.0}
    days = run({"A": series(1, 1, 1)}, benchmark=benchmark)
    assert [d.benchmark_value for d in days] == pytest.approx([1000.0, 1000.0, 1100.0])


def test_rebalancing_costs_money():
    prices = {"A": series(*range(100, 200)), "B": series(*[100] * 100)}
    free = run(prices, frequency="monthly")
    charged = run(prices, frequency="monthly", cost_bps=50)
    assert charged[-1].value < free[-1].value


def test_nothing_to_simulate():
    assert run({}) == []
    assert run({"A": series(1, 2)}, start=date(2030, 1, 1), end=date(2030, 2, 1)) == []


@pytest.mark.parametrize("cap", [0.25, 0.3, 0.5])
def test_cap_weights_never_breach_the_cap(cap):
    result = index_math.cap_weights({"A": 0.7, "B": 0.2, "C": 0.06, "D": 0.04}, cap)
    assert max(result.values()) <= cap + 1e-9
    assert sum(result.values()) == pytest.approx(1.0)


def test_an_unreachable_cap_gives_equal_weights():
    assert index_math.cap_weights({"A": 0.7, "B": 0.3}, 0.1) == {"A": 0.5, "B": 0.5}


@pytest.mark.asyncio
async def test_simultaneous_price_requests_do_not_mix(monkeypatch):
    """yf.download keeps results in module state, so parallel requests lost prices."""
    monkeypatch.undo()  # the suite stubs MarketDataService out

    class Ticker:
        def __init__(self, ticker):
            self.ticker = ticker

        def history(self, **_):
            time.sleep(0.01)
            if self.ticker == "BAD":
                raise RuntimeError("no such ticker")
            days = pd.to_datetime(["2024-01-02", "2024-01-03"])
            return pd.DataFrame({"Close": [float(len(self.ticker)), None]}, index=days)

    monkeypatch.setattr(market_data_service.yf, "Ticker", Ticker)
    when = pd.Timestamp("2024-01-01").to_pydatetime()
    groups = [["A", "BB", "BAD"], ["CCC"], ["DDDD", "EEEEE"]]
    results = await asyncio.gather(
        *(MarketDataService().get_prices_for_tickers(g, when, when) for g in groups)
    )
    assert [sorted(r) for r in results] == [["A", "BB"], ["CCC"], ["DDDD", "EEEEE"]]
    assert results[2]["EEEEE"] == [{"date": "2024-01-02", "close": 5.0}]
