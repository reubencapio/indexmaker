"""
Historical simulation of an index's rules over daily prices.

Pure arithmetic: no database and no network, so what a backtest claims can be
tested directly. Backtests, stress tests and the public demo all run through
:func:`simulate`, so they cannot disagree about how an index behaves.

Known limitation -- survivorship bias: the constituents are the index's *current*
members, so the simulation runs today's survivors backwards. Removing it needs
point-in-time membership, which the free data connectors do not provide.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from app.models.index import WeightingMethod
from app.services import index_math, rebalance_calendar
from app.services.index_math import Holding, IndexMathError

CAP_WEIGHTED = (WeightingMethod.MARKET_CAP.value, WeightingMethod.FREE_FLOAT_MARKET_CAP.value)

# Exchanges close on different days, so constituents do not all print on the
# first day of a window. Anything that starts trading within this many days is
# treated as having been there from the start; anything later is a new listing
# and joins at the next rebalance.
OPENING_GRACE = timedelta(days=10)

# A price older than this is a halted or delisted company, not a holiday. It is
# still used to value an existing holding, but nothing is bought at it.
STALE_AFTER = timedelta(days=10)

Prices = Mapping[str, Mapping[date, float]]


@dataclass(frozen=True)
class DayResult:
    """The simulated index at one day's close."""

    day: date
    value: float
    daily_return: float
    cumulative_return: float
    drawdown: float
    benchmark_value: float | None
    weights: dict[str, float]


def closes(history: Iterable[Mapping[str, Any]]) -> dict[date, float]:
    """Usable closes by day, from market data rows."""
    out: dict[date, float] = {}
    for row in history:
        close = row.get("close")
        # The second comparison drops NaN, which is not greater than anything.
        if close is not None and close > 0:
            out[date.fromisoformat(row["date"])] = float(close)
    return out


def target_weights(
    method: str,
    prices: Mapping[str, float],
    market_caps: Mapping[str, float | None],
    reference_prices: Mapping[str, float],
    max_weight: float | None,
) -> dict[str, float]:
    """
    Weights the methodology would set at the given prices.

    Cap weighting needs company sizes as of the day. Each known market cap is
    scaled by how far the price then was from the price the cap was measured at,
    which assumes a constant share count. Using today's caps unscaled would be
    look-ahead: it overweights whatever went on to grow the most.
    """
    if not prices:
        return {}

    weights: dict[str, float] = {}
    if method in CAP_WEIGHTED:
        caps = {
            ticker: cap * price / reference_prices[ticker]
            for ticker, price in prices.items()
            if (cap := market_caps.get(ticker)) and reference_prices.get(ticker)
        }
        total = sum(caps.values())
        if total > 0:
            weights = {ticker: cap / total for ticker, cap in caps.items()}

    if not weights:
        weights = dict.fromkeys(prices, 1.0 / len(prices))
    return index_math.cap_weights(weights, max_weight)


def simulate(
    *,
    prices: Prices,
    market_caps: Mapping[str, float | None],
    method: str,
    frequency: str,
    initial_value: float,
    start: date,
    end: date,
    max_weight: float | None = None,
    benchmark: Mapping[date, float] | None = None,
    cost_bps: float = 0.0,
) -> list[DayResult]:
    """
    Run the methodology from `start` to `end`, inclusive.

    Shares are fixed between rebalances and weights drift with prices. `prices`
    should run up to the present even when `end` is earlier, because the market
    caps are today's and are scaled back from each ticker's latest price.

    Returns an empty list if there is nothing to simulate.
    """
    reference = {t: series[max(series)] for t, series in prices.items() if series}
    windowed = {
        t: {day: px for day, px in series.items() if start <= day <= end}
        for t, series in prices.items()
    }
    windowed = {t: series for t, series in windowed.items() if series}
    if not windowed:
        return []

    first_days = {t: min(series) for t, series in windowed.items()}
    earliest = min(first_days.values())
    opening = max(day for day in first_days.values() if day <= earliest + OPENING_GRACE)

    all_days = sorted({day for series in windowed.values() for day in series})
    trading_days = [day for day in all_days if day >= opening]
    rebalance_days = rebalance_calendar.rebalance_dates(trading_days, frequency)

    last_price: dict[str, float] = {}
    last_seen: dict[str, date] = {}

    def observe(day: date) -> None:
        for ticker, series in windowed.items():
            if day in series:
                last_price[ticker] = series[day]
                last_seen[ticker] = day

    def tradable(day: date) -> dict[str, float]:
        return {t: px for t, px in last_price.items() if day - last_seen[t] <= STALE_AFTER}

    def targets(day: date) -> dict[str, float]:
        return target_weights(method, tradable(day), market_caps, reference, max_weight)

    for day in all_days:
        if day <= opening:
            observe(day)

    try:
        holdings, divisor = index_math.inception(
            target_weights=targets(opening), prices=last_price, base_value=initial_value
        )
    except IndexMathError:
        return []

    benchmark_values = _rebased(benchmark, trading_days, initial_value)

    results: list[DayResult] = []
    previous = peak = initial_value
    for i, day in enumerate(trading_days):
        observe(day)
        holdings = [Holding(h.ticker, last_price[h.ticker], h.shares) for h in holdings]
        value = index_math.index_level(holdings, divisor)

        if day in rebalance_days:
            before = index_math.weights(holdings)
            try:
                holdings, divisor = index_math.rebalance(
                    current=holdings,
                    target_weights=targets(day),
                    prices=last_price,
                    divisor=divisor,
                )
            except IndexMathError:
                # A rebalance that cannot be priced leaves the holdings alone.
                pass
            else:
                after = index_math.weights(holdings)
                turnover = (
                    sum(abs(after.get(t, 0.0) - before.get(t, 0.0)) for t in {*before, *after}) / 2
                )
                # The level absorbs the cost: trading is not free for a holder.
                cost = turnover * cost_bps / 10_000
                if cost:
                    value *= 1 - cost
                    divisor = index_math.divisor_for_level(holdings, value)

        peak = max(peak, value)
        results.append(
            DayResult(
                day=day,
                value=value,
                daily_return=value / previous - 1 if previous > 0 else 0.0,
                cumulative_return=value / initial_value - 1,
                drawdown=(peak - value) / peak if peak > 0 else 0.0,
                benchmark_value=benchmark_values[i] if benchmark_values else None,
                weights=index_math.weights(holdings),
            )
        )
        previous = value

    return results


def _rebased(
    benchmark: Mapping[date, float] | None, days: list[date], initial_value: float
) -> list[float] | None:
    """
    The benchmark on each of `days`, starting at `initial_value`.

    Carried forward over days its exchange was closed. None if it has no price
    around the opening day, since there would be nothing fair to compare from.
    """
    if not benchmark or not days:
        return None
    known = sorted(benchmark)
    before = [d for d in known if d <= days[0]]
    if before:
        base_day = before[-1]
    elif known[0] <= days[0] + OPENING_GRACE:
        base_day = known[0]
    else:
        return None

    base = current = benchmark[base_day]
    out: list[float] = []
    for day in days:
        current = benchmark.get(day, current)
        out.append(current / base * initial_value)
    return out
