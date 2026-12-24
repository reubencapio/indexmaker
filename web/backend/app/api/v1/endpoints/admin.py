"""
Admin dashboard endpoints.
"""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Query
from sqlalchemy import case, func, or_, select

from app.api.deps import CurrentAdminUser, DBSession
from app.api.v1.endpoints.indices import STALLED_BUILD
from app.models.index import Index, IndexComponent, IndexStatus
from app.models.user import User
from app.schemas.admin import AdminIndexList, AdminIndexRow

router = APIRouter()


@router.get("/stats")
async def get_admin_stats(
    db: DBSession,
    admin_user: CurrentAdminUser,
) -> dict:
    """Get global platform statistics (admin only)."""

    # Total Users
    result_users = await db.execute(select(func.count(User.id)))
    total_users = result_users.scalar() or 0

    # Active Users
    result_active = await db.execute(select(func.count(User.id)).where(User.is_active))
    active_users = result_active.scalar() or 0

    # Total Indices
    result_indices = await db.execute(select(func.count(Index.id)))
    total_indices = result_indices.scalar() or 0

    return {
        "total_users": total_users,
        "active_users": active_users,
        "total_indices": total_indices,
    }


@router.get("/indices", response_model=AdminIndexList)
async def list_all_indices(
    db: DBSession,
    admin_user: CurrentAdminUser,
    outcome: Literal["created", "failed", "building", "empty"] | None = None,
    search: str | None = Query(default=None, max_length=200),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> AdminIndexList:
    """
    Every user's indices, newest first, and how each one's latest build went.

    Outcomes: created (has companies), failed, building, and empty (saved, but
    with no companies in it). A build whose worker is gone counts as failed even
    if its owner has not been back to the site since.
    """
    companies = (
        select(func.count(IndexComponent.id))
        .where(IndexComponent.index_id == Index.id, IndexComponent.is_active)
        .correlate(Index)
        .scalar_subquery()
    )
    building = Index.status == IndexStatus.BUILDING.value
    stalled = building & (Index.updated_at < datetime.now(timezone.utc) - STALLED_BUILD)
    result = case(
        (or_(Index.status == IndexStatus.ERROR.value, stalled), "failed"),
        (building, "building"),
        (companies > 0, "created"),
        else_="empty",
    )

    rows = (
        select(
            Index.id,
            Index.name,
            Index.generation_prompt,
            Index.created_at,
            Index.updated_at,
            User.email.label("owner_email"),
            User.full_name.label("owner_name"),
            companies.label("companies"),
            result.label("outcome"),
            case(
                (Index.generation_prompt.is_not(None), "ai"),
                else_="rules",
            ).label("method"),
            case(
                (stalled, "The build was interrupted."),
                (Index.status == IndexStatus.ERROR.value, Index.error_message),
            ).label("error"),
        )
        .join(User, User.id == Index.owner_id)
        .subquery()
    )

    matches = []
    if search and search.strip():
        term = search.strip()
        matches.append(
            or_(
                rows.c.name.icontains(term, autoescape=True),
                rows.c.owner_email.icontains(term, autoescape=True),
                rows.c.generation_prompt.icontains(term, autoescape=True),
            )
        )

    counted = await db.execute(
        select(rows.c.outcome, func.count()).where(*matches).group_by(rows.c.outcome)
    )
    counts = {"created": 0, "failed": 0, "building": 0, "empty": 0}
    counts.update((name, total) for name, total in counted.all())

    if outcome:
        matches.append(rows.c.outcome == outcome)
    page = await db.execute(
        select(rows)
        .where(*matches)
        .order_by(rows.c.created_at.desc(), rows.c.id)
        .offset(skip)
        .limit(limit)
    )

    return AdminIndexList(
        items=[AdminIndexRow.model_validate(row) for row in page.all()],
        total=counts[outcome] if outcome else sum(counts.values()),
        counts=counts,
    )
