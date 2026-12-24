"""
Stress tests: how an index's current members came through past market falls.

Each scenario runs the same simulation as a backtest, over a fixed historical
window from market peak to trough. Many of today's companies were not listed
then, so every result states how much of the index had prices.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.core.config import settings
from app.models.index import Index
from app.services import simulation
from app.services.market_data_service import MarketDataService


@dataclass(frozen=True)
class Scenario:
    id: str
    name: str
    description: str
    start: date
    end: date


# S&P 500 closing peak to closing trough.
SCENARIOS = (
    Scenario(
        "gfc",
        "2008 financial crisis",
        "Banking collapse and global recession",
        date(2007, 10, 9),
        date(2009, 3, 9),
    ),
    Scenario(
        "q4_2018",
        "Late 2018 sell-off",
        "Rising rates and trade tension",
        date(2018, 9, 20),
        date(2018, 12, 24),
    ),
    Scenario(
        "covid",
        "Covid crash",
        "The fastest bear market on record",
        date(2020, 2, 19),
        date(2020, 3, 23),
    ),
    Scenario(
        "rates_2022",
        "2022 rate rises",
        "Inflation and rapid rate increases",
        date(2022, 1, 3),
        date(2022, 10, 12),
    ),
)

# Below this share of members, a result describes different companies from the
# ones in the index, so none is given.
MIN_COVERAGE = 0.5


class StressUnavailableError(Exception):
    """No price history could be loaded."""


async def run_stress_tests(
    index: Index, benchmark: str = "SPY", market_data: MarketDataService | None = None
) -> list[dict[str, Any]]:
    """Every scenario for `index`, oldest first."""
    components = [c for c in index.components if c.is_active]
    tickers = [c.ticker for c in components]
    if not tickers:
        raise StressUnavailableError("This index has no constituents yet.")

    history = await (market_data or MarketDataService()).get_prices_for_tickers(
        sorted({*tickers, benchmark}),
        datetime.combine(SCENARIOS[0].start, datetime.min.time()) - timedelta(days=10),
        datetime.now(timezone.utc) + timedelta(days=1),
    )
    series = {ticker: simulation.closes(rows) for ticker, rows in history.items()}
    if not any(series.get(t) for t in tickers):
        raise StressUnavailableError("Price history is not available right now. Try again soon.")

    return [_run(index, components, series, benchmark, s) for s in SCENARIOS]


def _run(
    index: Index,
    components: list[Any],
    series: dict[str, dict[date, float]],
    benchmark: str,
    scenario: Scenario,
) -> dict[str, Any]:
    latest_start = scenario.start + simulation.OPENING_GRACE
    # Only members already trading when the fall began: one that listed half way
    # down would make the fall look smaller than it was.
    covered = [
        c.ticker
        for c in components
        if (prices := series.get(c.ticker)) and min(prices) <= latest_start
    ]
    result: dict[str, Any] = {
        "id": scenario.id,
        "name": scenario.name,
        "description": scenario.description,
        "start_date": scenario.start.isoformat(),
        "end_date": scenario.end.isoformat(),
        "covered": len(covered),
        "constituents": len(components),
        "index_return": None,
        "benchmark_return": None,
        "max_drawdown": None,
    }
    if len(covered) < MIN_COVERAGE * len(components):
        return result

    days = simulation.simulate(
        prices={t: series[t] for t in covered},
        market_caps={c.ticker: c.market_cap for c in components},
        method=index.weighting_method,
        frequency=index.rebalance_frequency,
        initial_value=1000.0,
        start=scenario.start,
        end=scenario.end,
        max_weight=index.max_weight,
        benchmark=series.get(benchmark),
        cost_bps=settings.TRANSACTION_COST_BPS,
    )
    if len(days) < 2:
        return result

    result["index_return"] = days[-1].cumulative_return
    result["max_drawdown"] = -max(d.drawdown for d in days)
    if days[-1].benchmark_value is not None:
        result["benchmark_return"] = days[-1].benchmark_value / 1000.0 - 1
    return result
