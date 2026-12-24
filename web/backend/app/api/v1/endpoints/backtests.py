"""
Backtest endpoints.

Run and manage historical backtests for indices.
"""

from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DBSession
from app.core.plans import FEATURE_STRESS_TEST, require_feature
from app.models.backtest import Backtest, BacktestStatus
from app.models.index import Index
from app.schemas.backtest import BacktestCreate, BacktestListResponse, BacktestResponse
from app.services.stress_service import StressUnavailableError, run_stress_tests

router = APIRouter()


@router.post("", response_model=BacktestResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_backtest(
    db: DBSession,
    current_user: CurrentUser,
    index_id: str,
    backtest_in: BacktestCreate,
) -> Backtest:
    """
    Create and run a new backtest.

    The backtest runs asynchronously via Celery.
    Poll the status endpoint to check progress.

    Args:
        index_id: ID of the index to backtest
        backtest_in: Backtest configuration

    Returns:
        Created backtest (status will be 'pending')
    """
    # Verify index ownership
    result = await db.execute(
        select(Index).where(Index.id == index_id).options(selectinload(Index.components))
    )
    index = result.scalar_one_or_none()

    if not index:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Index not found",
        )

    if index.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    # Validate date range
    if backtest_in.start_date >= backtest_in.end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Start date must be before end date",
        )

    # Create backtest record
    backtest = Backtest(
        index_id=index.id,
        name=backtest_in.name,
        start_date=backtest_in.start_date,
        end_date=backtest_in.end_date,
        initial_value=backtest_in.initial_value,
        benchmark_ticker=backtest_in.benchmark_ticker,
        status=BacktestStatus.PENDING.value,
    )

    db.add(backtest)
    await db.commit()
    await db.refresh(backtest)

    # Run task (sync in dev, async via Celery in production)
    from app.core.task_runner import run_task_async
    from app.tasks import run_backtest_async, run_backtest_task

    await run_task_async(run_backtest_task, run_backtest_async, str(backtest.id))

    return backtest


@router.get("", response_model=list[BacktestListResponse])
async def list_backtests(
    db: DBSession,
    current_user: CurrentUser,
    index_id: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
) -> list[Backtest]:
    """
    List backtests.

    Args:
        index_id: Filter by index ID
        skip: Pagination offset
        limit: Maximum results
    """
    query = (
        select(Backtest)
        .join(Index)
        .where(Index.owner_id == current_user.id)
        .order_by(Backtest.created_at.desc())
    )

    if index_id:
        query = query.where(Backtest.index_id == index_id)

    query = query.offset(skip).limit(limit)

    result = await db.execute(query)
    return list(result.scalars().all())


@router.get("/{backtest_id}", response_model=BacktestResponse)
async def get_backtest(
    db: DBSession,
    current_user: CurrentUser,
    backtest_id: str,
) -> Backtest:
    """
    Get backtest details including results.

    Returns full backtest data with time series for charting.
    """
    result = await db.execute(
        select(Backtest).where(Backtest.id == backtest_id).options(selectinload(Backtest.index))
    )
    backtest = result.scalar_one_or_none()

    if not backtest:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Backtest not found",
        )

    if backtest.index.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    return backtest


@router.delete("/{backtest_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_backtest(
    db: DBSession,
    current_user: CurrentUser,
    backtest_id: str,
) -> None:
    """Delete a backtest."""
    result = await db.execute(
        select(Backtest).where(Backtest.id == backtest_id).options(selectinload(Backtest.index))
    )
    backtest = result.scalar_one_or_none()

    if not backtest:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Backtest not found",
        )

    if backtest.index.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    await db.delete(backtest)
    await db.commit()


@router.get("/{backtest_id}/stress")
async def get_stress_tests(
    db: DBSession, current_user: CurrentUser, backtest_id: str
) -> list[dict[str, Any]]:
    """
    How the backtested index came through past market falls (Pro).

    Raises 402 on a plan without stress tests.
    """
    result = await db.execute(
        select(Backtest)
        .join(Index)
        .where(Backtest.id == backtest_id, Index.owner_id == current_user.id)
        .options(selectinload(Backtest.index).selectinload(Index.components))
    )
    backtest = result.scalar_one_or_none()
    if not backtest:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Backtest not found")

    require_feature(current_user.tier, FEATURE_STRESS_TEST)
    try:
        return await run_stress_tests(backtest.index, backtest.benchmark_ticker or "SPY")
    except StressUnavailableError as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e))


@router.get("/{backtest_id}/status")
async def get_backtest_status(
    db: DBSession,
    current_user: CurrentUser,
    backtest_id: str,
) -> dict:
    """
    Get backtest status for polling.

    Lightweight endpoint for checking progress.
    """
    result = await db.execute(
        select(Backtest.status, Backtest.progress, Backtest.error_message)
        .join(Index)
        .where(Backtest.id == backtest_id, Index.owner_id == current_user.id)
    )
    row = result.one_or_none()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Backtest not found",
        )

    return {
        "status": row.status,
        "progress": row.progress,
        "error_message": row.error_message,
    }
