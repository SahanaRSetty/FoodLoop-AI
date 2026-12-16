"""Impact analytics, assumption sets, estimates, NGO impact, and CSV reporting endpoints."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.impact import (
    ImpactAnalyticsSummaryResponse,
    ImpactAssumptionSetCreate,
    ImpactAssumptionSetResponse,
    ImpactEstimateCreate,
    ImpactEstimateResponse,
    NgoImpactItem,
)
from app.services.impact import (
    compute_impact_estimate,
    create_assumption_set,
    get_impact_summary,
    list_assumption_sets,
    list_impact_estimates,
    list_ngo_impact,
    render_impact_csv_report,
)

router = APIRouter(prefix="/impact", tags=["Impact Analytics"])


@router.get("/summary", response_model=ImpactAnalyticsSummaryResponse)
async def read_impact_summary(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ImpactAnalyticsSummaryResponse:
    _ = current
    return await get_impact_summary(db, start_date=start_date, end_date=end_date)


@router.get("/ngos", response_model=list[NgoImpactItem])
async def read_ngo_impact(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NgoImpactItem]:
    return await list_ngo_impact(db, current)


@router.get("/assumption-sets", response_model=list[ImpactAssumptionSetResponse])
async def read_assumption_sets(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ImpactAssumptionSetResponse]:
    _ = current
    rows = await list_assumption_sets(db)
    return [ImpactAssumptionSetResponse.model_validate(r) for r in rows]


@router.post("/assumption-sets", response_model=ImpactAssumptionSetResponse, status_code=status.HTTP_201_CREATED)
async def add_assumption_set(
    payload: ImpactAssumptionSetCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ImpactAssumptionSetResponse:
    row = await create_assumption_set(db, current, payload)
    return ImpactAssumptionSetResponse.model_validate(row)


@router.get("/estimates", response_model=PaginatedResponse[ImpactEstimateResponse])
async def read_impact_estimates(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ImpactEstimateResponse]:
    _ = current
    rows, total = await list_impact_estimates(db, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[ImpactEstimateResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/estimates", response_model=ImpactEstimateResponse, status_code=status.HTTP_201_CREATED)
async def create_impact_estimate(
    payload: ImpactEstimateCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ImpactEstimateResponse:
    est = await compute_impact_estimate(db, current, payload)
    return ImpactEstimateResponse.model_validate(est)


@router.get("/report.csv")
async def download_impact_csv(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    _ = current
    csv_body = await render_impact_csv_report(db, start_date=start_date, end_date=end_date)
    return Response(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="foodloop-impact-report.csv"'},
    )
