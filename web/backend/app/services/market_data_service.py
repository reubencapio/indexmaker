"""
Market data service.

Fetches and caches market data from external sources (Yahoo Finance).
Uses the indexforge library's data connectors.
"""

import asyncio
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, TypeVar

import yfinance as yf

logger = logging.getLogger(__name__)

T = TypeVar("T")

# yfinance performs blocking HTTP requests with no timeout of its own. Every call
# is therefore pushed onto a worker thread and bounded here, so a slow or
# unreachable Yahoo endpoint can never stall the event loop indefinitely.
YF_TIMEOUT_SECONDS = 15.0
# Loading several histories gets longer: Yahoo is slow to answer for a ticker that
# does not exist, and giving up loses the prices of every other ticker too.
YF_PRICES_TIMEOUT_SECONDS = 30.0
YF_SECONDS_PER_TICKER = 0.25
YF_WORKERS = 8


def _price_histories(tickers: list[str], start: str, end: str) -> dict[str, Any]:
    """
    Daily prices per ticker, adjusted for splits and dividends.

    Not ``yf.download``: that collects results in module-level state, so two
    requests running at once lose each other's prices.
    """

    def fetch(ticker: str) -> Any:
        try:
            return yf.Ticker(ticker).history(start=start, end=end, auto_adjust=True)
        except Exception:
            # One bad ticker must not cost the others their prices.
            logger.warning("Could not load prices for %s", ticker, exc_info=True)
            return None

    with ThreadPoolExecutor(max_workers=YF_WORKERS) as pool:
        return dict(zip(tickers, pool.map(fetch, tickers), strict=True))


class MarketDataService:
    """
    Service for fetching market data.

    Uses yfinance for free market data access.

    All yfinance access goes through :meth:`_run_blocking`. yfinance is a
    synchronous library, so calling it directly from these coroutines would
    block the whole event loop for the duration of the network round-trip --
    stalling every other in-flight request, not just this one.
    """

    def __init__(self) -> None:
        self._cache: dict[str, dict[str, Any]] = {}

    @staticmethod
    async def _run_blocking(
        func: Callable[..., T], *args: Any, timeout: float = YF_TIMEOUT_SECONDS
    ) -> T | None:
        """
        Run a blocking yfinance call in a worker thread, bounded by a timeout.

        Returns None if the call times out, so callers fall back to their normal
        "no data" path instead of hanging.
        """
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(func, *args),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            logger.warning(
                "Market data call %s timed out after %ss",
                getattr(func, "__name__", func),
                timeout,
            )
            return None

    async def get_security_info(self, ticker: str) -> dict[str, Any] | None:
        """
        Get security information.

        Args:
            ticker: Stock ticker symbol

        Returns:
            Security info dict or None if not found
        """
        try:
            info = await self._run_blocking(lambda: yf.Ticker(ticker).info)

            if not info or info.get("regularMarketPrice") is None:
                return None

            return {
                "ticker": ticker,
                "name": info.get("longName") or info.get("shortName"),
                "sector": info.get("sector"),
                "industry": info.get("industry"),
                "country": info.get("country"),
                "currency": info.get("currency", "USD"),
                "market_cap": info.get("marketCap"),
                "price": info.get("regularMarketPrice"),
                "avg_volume": info.get("averageVolume"),
                "pe_ratio": info.get("trailingPE"),
                "dividend_yield": info.get("dividendYield"),
            }
        except Exception:
            return None

    async def get_price_history(
        self,
        ticker: str,
        start_date: datetime,
        end_date: datetime,
    ) -> list[dict[str, Any]]:
        """
        Get historical price data.

        Args:
            ticker: Stock ticker symbol
            start_date: Start date
            end_date: End date

        Returns:
            List of OHLCV data points
        """
        try:
            hist = await self._run_blocking(
                lambda: yf.Ticker(ticker).history(
                    start=start_date.strftime("%Y-%m-%d"),
                    end=end_date.strftime("%Y-%m-%d"),
                )
            )

            if hist is None or hist.empty:
                return []

            result = []
            for date, row in hist.iterrows():
                result.append(
                    {
                        "date": date.strftime("%Y-%m-%d"),
                        "open": float(row["Open"]),
                        "high": float(row["High"]),
                        "low": float(row["Low"]),
                        "close": float(row["Close"]),
                        "volume": float(row["Volume"]),
                    }
                )
            return result
        except Exception:
            return []

    async def get_prices_for_tickers(
        self,
        tickers: list[str],
        start_date: datetime,
        end_date: datetime,
    ) -> dict[str, list[dict[str, Any]]]:
        """
        Get historical prices for multiple tickers.

        Args:
            tickers: List of ticker symbols
            start_date: Start date
            end_date: End date

        Returns:
            Dict mapping ticker to price history
        """
        try:
            histories = await self._run_blocking(
                _price_histories,
                tickers,
                start_date.strftime("%Y-%m-%d"),
                end_date.strftime("%Y-%m-%d"),
                timeout=YF_PRICES_TIMEOUT_SECONDS + YF_SECONDS_PER_TICKER * len(tickers),
            )
            result = {}
            for ticker, history in (histories or {}).items():
                if history is None or history.empty:
                    continue
                result[ticker] = [
                    {"date": day.strftime("%Y-%m-%d"), "close": float(close)}
                    for day, close in history["Close"].dropna().items()
                ]
            return result
        except Exception:
            # Callers treat no prices as "unavailable", which hides a bug here
            # completely unless it is logged.
            logger.exception("Could not load prices for %s", tickers)
            return {}

    async def search_securities(
        self,
        query: str,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """
        Search for securities.

        Note: yfinance doesn't have a search API, so we try to look up the query
        as a ticker directly. For production, use a proper search API.

        Args:
            query: Search term
            limit: Maximum results

        Returns:
            List of search results
        """
        # Try direct ticker lookup
        results = []
        try:
            info = await self._run_blocking(lambda: yf.Ticker(query.upper()).info)
            if info and info.get("regularMarketPrice"):
                results.append(
                    {
                        "ticker": query.upper(),
                        "name": info.get("longName") or info.get("shortName", query),
                        "exchange": info.get("exchange"),
                        "type": info.get("quoteType"),
                    }
                )
        except Exception:
            pass

        return results[:limit]
