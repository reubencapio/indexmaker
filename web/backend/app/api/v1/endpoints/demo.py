"""
Public backtests a visitor can run before signing up.

Three fixed examples, and a basket of the visitor's own tickers. Results come
from the same simulation customers use and are kept for half a day. Custom
baskets are small, have their own rate limit (see `rate_limit`), and only a few
run at once, so the public page cannot use up the data source for customers.
"""

import asyncio
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.core.config import settings
from app.services import analytics_math, simulation
from app.services.analytics_math import Point
from app.services.backtest_service import SURVIVORSHIP_NOTE
from app.services.market_data_service import MarketDataService

logger = logging.getLogger(__name__)

router = APIRouter()

YEARS = 5
BENCHMARK = "SPY"
CACHE_SECONDS = 12 * 3600
# After a failure, wait before asking the data source again: every landing page
# view would otherwise repeat a request that has just been refused.
RETRY_SECONDS = 300
CHART_POINTS = 130
MAX_TICKERS = 10
MAX_CACHED_BASKETS = 200
# About three months: less says nothing about how a basket behaves.
MIN_DAYS = 60
# Late enough into the window to be a new listing rather than a holiday.
NEW_LISTING_GRACE = timedelta(days=10)
TICKER = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,14}")


@dataclass(frozen=True)
class Example:
    name: str
    rules: str
    members: dict[str, str]


# Chosen to show different shapes, including one that has trailed the market.
EXAMPLES: dict[str, Example] = {
    "faang": Example(
        "FAANG",
        "Five large US technology companies, equal weighted, rebalanced quarterly",
        {
            "META": "Meta Platforms",
            "AAPL": "Apple",
            "AMZN": "Amazon",
            "NFLX": "Netflix",
            "GOOGL": "Alphabet",
        },
    ),
    "dividend": Example(
        "Household dividend payers",
        "Ten US consumer and healthcare names, equal weighted, rebalanced quarterly",
        {
            "PG": "Procter & Gamble",
            "KO": "Coca-Cola",
            "PEP": "PepsiCo",
            "JNJ": "Johnson & Johnson",
            "MCD": "McDonald's",
            "WMT": "Walmart",
            "CL": "Colgate-Palmolive",
            "KMB": "Kimberly-Clark",
            "ABT": "Abbott Laboratories",
            "MDT": "Medtronic",
        },
    ),
    "banks": Example(
        "US banks",
        "Six large US banks, equal weighted, rebalanced quarterly",
        {
            "JPM": "JPMorgan Chase",
            "BAC": "Bank of America",
            "WFC": "Wells Fargo",
            "C": "Citigroup",
            "GS": "Goldman Sachs",
            "MS": "Morgan Stanley",
        },
    ),
}

_cache: dict[str, tuple[float, dict[str, Any] | None]] = {}
_locks: dict[str, asyncio.Lock] = {key: asyncio.Lock() for key in EXAMPLES}
_baskets: dict[tuple[str, ...], tuple[float, dict[str, Any]]] = {}
_running = asyncio.Semaphore(3)


class Basket(BaseModel):
    tickers: list[str] = Field(min_length=1, max_length=MAX_TICKERS)


class UnknownTickersError(ValueError):
    pass


class TooShortError(ValueError):
    pass


@router.get("/examples")
async def list_examples() -> list[dict[str, Any]]:
    """The example indices on offer."""
    return [
        {"id": key, "name": e.name, "rules": e.rules, "count": len(e.members)}
        for key, e in EXAMPLES.items()
    ]


@router.get("/examples/{example_id}")
async def get_example(example_id: str) -> dict[str, Any]:
    """A five-year backtest of one example index against the S&P 500."""
    if example_id not in EXAMPLES:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Example not found")

    # One caller computes; the rest wait for its answer.
    async with _locks[example_id]:
        now = time.monotonic()
        cached = _cache.get(example_id)
        if cached is None or now >= cached[0]:
            try:
                result = await _compute(EXAMPLES[example_id])
            except Exception:
                logger.exception("Could not compute example %s", example_id)
                result = None
            cached = (now + (CACHE_SECONDS if result else RETRY_SECONDS), result)
            _cache[example_id] = cached

    if cached[1] is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="This example is not available right now.",
        )
    return {"id": example_id, **cached[1]}


@router.post("/backtest")
async def backtest_basket(basket: Basket) -> dict[str, Any]:
    """A five-year, equal-weighted backtest of the visitor's own tickers."""
    tickers = list(dict.fromkeys(_normalise(t) for t in basket.tickers))
    malformed = [t for t in tickers if not TICKER.fullmatch(t)]
    if malformed:
        raise _unknown(malformed)

    key = tuple(sorted(tickers))
    cached = _baskets.get(key)
    if cached is None or time.monotonic() >= cached[0]:
        try:
            async with _running:
                result = await _compute(
                    Example(
                        _basket_name(tickers),
                        "Your companies, equal weighted, rebalanced quarterly",
                        {t: t for t in tickers},
                    )
                )
        except UnknownTickersError as e:
            raise _unknown(e.args[0]) from e
        except TooShortError as e:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="These companies have traded for less than three months, which is "
                "too short to test. Add one with a longer history.",
            ) from e
        except Exception:
            logger.exception("Could not backtest a visitor's basket")
            result = None
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Prices could not be loaded right now. Please try again in a minute.",
            )
        while len(_baskets) >= MAX_CACHED_BASKETS:
            _baskets.pop(next(iter(_baskets)))
        cached = (time.monotonic() + CACHE_SECONDS, result)
        _baskets[key] = cached
    return {"id": "custom", **cached[1]}


def _normalise(ticker: str) -> str:
    """Yahoo writes US share classes with a dash: BRK.B is BRK-B there."""
    return re.sub(r"^([A-Z]+)\.([AB])$", r"\1-\2", ticker.strip().upper())


def _basket_name(tickers: list[str]) -> str:
    if len(tickers) > 3:
        return f"{', '.join(tickers[:2])} and {len(tickers) - 2} more"
    return " and ".join(filter(None, [", ".join(tickers[:-1]), tickers[-1]]))


def _unknown(tickers: list[str]) -> HTTPException:
    names = ", ".join(t[:15] for t in tickers)
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail=f"No prices found for {names}. Check the ticker, and add the exchange "
        "for companies outside the US, such as ASML.AS.",
    )


async def _compute(example: Example) -> dict[str, Any] | None:
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=round(YEARS * 365.25))
    history = await MarketDataService().get_prices_for_tickers(
        [*example.members, BENCHMARK], start, now + timedelta(days=1)
    )
    series = {ticker: simulation.closes(rows) for ticker, rows in history.items()}
    if not series.get(BENCHMARK):
        return None
    # A missing member would make this a different index from the one described.
    missing = [t for t in example.members if not series.get(t)]
    if missing:
        raise UnknownTickersError(missing)

    days = simulation.simulate(
        prices={t: series[t] for t in example.members},
        market_caps={},
        method="equal_weight",
        frequency="quarterly",
        initial_value=10_000.0,
        start=start.date(),
        end=now.date(),
        benchmark=series[BENCHMARK],
        cost_bps=settings.TRANSACTION_COST_BPS,
    )
    if len(days) < MIN_DAYS:
        raise TooShortError
    if days[-1].benchmark_value is None:
        return None

    stats = analytics_math.summarize(
        [Point(d.day, d.value) for d in days],
        [Point(d.day, d.benchmark_value or 0.0) for d in days],
    )
    joined = {t: min(series[t]) for t in example.members}
    late = {t: day for t, day in joined.items() if day > days[0].day + NEW_LISTING_GRACE}
    step = max(1, len(days) // CHART_POINTS)
    sampled = [*days[:-1:step], days[-1]]
    return {
        "name": example.name,
        "rules": example.rules,
        "benchmark": "S&P 500 (SPY)",
        "start_date": days[0].day.isoformat(),
        "end_date": days[-1].day.isoformat(),
        "initial_value": 10_000.0,
        "members": [
            {"ticker": t, "name": name, "weight": days[-1].weights.get(t, 0.0)}
            for t, name in example.members.items()
        ],
        "series": [
            {
                "date": d.day.isoformat(),
                "value": round(d.value, 2),
                "benchmark": round(d.benchmark_value or 0.0, 2),
            }
            for d in sampled
        ],
        "stats": {
            key: stats[key]
            for key in (
                "total_return",
                "benchmark_total_return",
                "annualized_return",
                "volatility",
                "max_drawdown",
            )
        },
        "transaction_cost_bps": settings.TRANSACTION_COST_BPS,
        "joined_later": {t: day.isoformat() for t, day in late.items()},
        "caveat": SURVIVORSHIP_NOTE,
    }
