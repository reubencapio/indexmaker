"""
Backtest service.

Runs historical backtests for indices and calculates performance metrics.
"""

import logging
import math
from datetime import datetime, timedelta, timezone

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.models.backtest import Backtest, BacktestResult, BacktestStatus
from app.models.index import Index
from app.services import simulation
from app.services.market_data_service import MarketDataService
from app.services.simulation import DayResult

logger = logging.getLogger(__name__)

# Surfaced with every backtest. The number this qualifies is the one people use to
# decide whether to allocate, so the caveat travels with it rather than living in a
# docstring nobody reads.
SURVIVORSHIP_NOTE = (
    "Results use the index's current constituents applied to historical prices. "
    "Companies that were eligible during the period but have since been removed, "
    "delisted or acquired are not represented, so returns are optimistic. "
    "Point-in-time constituent history is required to remove this bias."
)


class BacktestService:
    """
    Service for running backtests.

    Simulates historical index performance using actual market data.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.market_data = MarketDataService()

    async def run_backtest(self, backtest_id: str) -> None:
        """
        Run a backtest.

        Args:
            backtest_id: ID of the backtest to run
        """
        # Load backtest with index
        result = await self.db.execute(
            select(Backtest)
            .where(Backtest.id == backtest_id)
            .options(selectinload(Backtest.index).selectinload(Index.components))
        )
        backtest = result.scalar_one_or_none()

        if not backtest:
            return

        try:
            # Update status
            backtest.status = BacktestStatus.RUNNING.value
            backtest.progress = 0.0
            await self.db.commit()

            # Get components
            components = [c for c in backtest.index.components if c.is_active]

            if not components:
                raise ValueError("No active components in index")

            tickers = [c.ticker for c in components]

            # Up to today even when the backtest ends earlier: the stored market
            # caps are current, and are scaled back from each latest price.
            end = backtest.end_date
            history = await self.market_data.get_prices_for_tickers(
                sorted({*tickers, *filter(None, [backtest.benchmark_ticker])}),
                backtest.start_date,
                max(end, datetime.now(timezone.utc)) + timedelta(days=1),
            )
            series = {ticker: simulation.closes(rows) for ticker, rows in history.items()}
            prices = {t: series[t] for t in tickers if series.get(t)}

            if not prices:
                raise ValueError(
                    "No price history could be loaded for this index's constituents. "
                    "Please try again in a few minutes."
                )

            backtest.progress = 40.0
            await self.db.commit()

            days = simulation.simulate(
                prices=prices,
                market_caps={c.ticker: c.market_cap for c in components},
                method=backtest.index.weighting_method,
                frequency=backtest.index.rebalance_frequency,
                initial_value=backtest.initial_value,
                start=backtest.start_date.date(),
                end=end.date(),
                max_weight=backtest.index.max_weight,
                benchmark=series.get(backtest.benchmark_ticker or ""),
                cost_bps=settings.TRANSACTION_COST_BPS,
            )
            if len(days) < 2:
                raise ValueError(
                    "There are no trading days with prices in that period. Choose a longer range."
                )
            results = [self._record(backtest, day) for day in days]
            self.db.add_all(results)

            backtest.progress = 80.0
            await self.db.commit()

            # Calculate summary statistics
            await self._calculate_statistics(backtest, results)

            # Mark complete
            backtest.status = BacktestStatus.COMPLETED.value
            backtest.progress = 100.0
            backtest.completed_at = datetime.now(timezone.utc)

        except ValueError as e:
            # Written for the user.
            backtest.status = BacktestStatus.FAILED.value
            backtest.error_message = str(e)
        except Exception:
            logger.exception("Backtest %s failed", backtest_id)
            backtest.status = BacktestStatus.FAILED.value
            backtest.error_message = "The backtest could not be completed. Please try again."

        await self.db.commit()

    @staticmethod
    def _record(backtest: Backtest, day: DayResult) -> BacktestResult:
        benchmark_return = (
            day.benchmark_value / backtest.initial_value - 1
            if day.benchmark_value is not None
            else None
        )
        return BacktestResult(
            backtest_id=backtest.id,
            date=datetime.combine(day.day, datetime.min.time(), tzinfo=timezone.utc),
            portfolio_value=day.value,
            daily_return=day.daily_return,
            cumulative_return=day.cumulative_return,
            drawdown=day.drawdown,
            benchmark_value=day.benchmark_value,
            benchmark_return=benchmark_return,
            excess_return=(
                day.cumulative_return - benchmark_return if benchmark_return is not None else None
            ),
            holdings=day.weights,
        )

    async def _calculate_statistics(
        self,
        backtest: Backtest,
        results: list[BacktestResult],
    ) -> None:
        """
        Calculate summary statistics from backtest results.
        """
        if not results:
            return

        # Convert to pandas for easier calculation
        returns = [r.daily_return for r in results]
        values = [r.portfolio_value for r in results]

        df = pd.DataFrame({"return": returns, "value": values})

        # Total return
        backtest.final_value = results[-1].portfolio_value
        backtest.total_return = results[-1].cumulative_return

        # Annualized return
        trading_days = len(results)
        years = trading_days / 252
        if years > 0 and backtest.total_return is not None:
            backtest.annualized_return = (1 + backtest.total_return) ** (1 / years) - 1

        # Volatility (annualized)
        if len(returns) > 1:
            backtest.volatility = float(df["return"].std() * math.sqrt(252))

        # Sharpe ratio (assuming 0% risk-free rate)
        if backtest.volatility and backtest.volatility > 0 and backtest.annualized_return:
            backtest.sharpe_ratio = backtest.annualized_return / backtest.volatility

        # Max drawdown
        backtest.max_drawdown = max(r.drawdown for r in results)

        # Benchmark return
        if results[-1].benchmark_return is not None:
            backtest.benchmark_return = results[-1].benchmark_return

        # Store time series for charts
        backtest.daily_values = {r.date.strftime("%Y-%m-%d"): r.portfolio_value for r in results}
        backtest.benchmark_values = {
            r.date.strftime("%Y-%m-%d"): r.benchmark_value
            for r in results
            if r.benchmark_value is not None
        }
        backtest.drawdown_series = {r.date.strftime("%Y-%m-%d"): r.drawdown for r in results}
