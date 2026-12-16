"""Service layer for impact analytics & reporting — strictly separating verified, estimated, and simulated metrics."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, time, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_user_organisation_ids
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.database.models import (
    AuditEvent,
    DistributionVerification,
    Donation,
    DonationItem,
    FoodCategory,
    ImpactAssumptionSet,
    ImpactEstimate,
    NgoProfile,
    TransportAssignment,
    TransportSimulationRecord,
    VerifiedDistribution,
)
from app.schemas.impact import (
    CategoryImpactItem,
    EstimatedImpactSummary,
    ImpactAnalyticsSummaryResponse,
    ImpactAssumptionSetCreate,
    ImpactEstimateCreate,
    NgoImpactItem,
    SimulatedActivitySummary,
    TimeSeriesImpactPoint,
    VerifiedDistributionSummary,
)
from app.services.donations import get_donation


async def create_assumption_set(
    db: AsyncSession, current: AuthenticatedUser, payload: ImpactAssumptionSetCreate
) -> ImpactAssumptionSet:
    if not current.has_any_role("admin", "operator"):
        raise ForbiddenError("Requires admin or operator role to create assumption sets")
    item = ImpactAssumptionSet(**payload.model_dump(), is_active=True)
    db.add(item)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(f"Assumption set '{payload.version_code}' already exists") from exc
    await db.refresh(item)
    return item


async def list_assumption_sets(db: AsyncSession) -> list[ImpactAssumptionSet]:
    stmt = select(ImpactAssumptionSet).where(ImpactAssumptionSet.is_active.is_(True)).order_by(
        ImpactAssumptionSet.version_code
    )
    return list((await db.execute(stmt)).scalars().all())


async def compute_impact_estimate(
    db: AsyncSession, current: AuthenticatedUser, payload: ImpactEstimateCreate
) -> ImpactEstimate:
    donation = await get_donation(db, current, payload.donation_id)
    assumptions = (
        await db.execute(
            select(ImpactAssumptionSet).where(ImpactAssumptionSet.id == payload.assumption_set_id)
        )
    ).scalar_one_or_none()
    if assumptions is None:
        raise NotFoundError("Impact assumption set not found")

    # Prevent duplicate estimate for same (donation_id, assumption_set_id)
    existing = (
        await db.execute(
            select(ImpactEstimate).where(
                ImpactEstimate.donation_id == donation.id,
                ImpactEstimate.assumption_set_id == assumptions.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    verified_rec = (
        await db.execute(
            select(VerifiedDistribution).where(VerifiedDistribution.donation_id == donation.id)
        )
    ).scalar_one_or_none()

    has_sim = (
        await db.execute(
            select(func.count(TransportAssignment.id)).where(
                TransportAssignment.donation_id == donation.id,
                TransportAssignment.execution_mode == "simulation",
            )
        )
    ).scalar_one() > 0

    weight_kg = verified_rec.verified_weight_kg if verified_rec is not None else donation.total_estimated_weight_kg
    meals = (weight_kg / assumptions.kg_per_meal).quantize(Decimal("0.01"))
    co2e = (weight_kg * assumptions.co2e_kg_per_kg_food).quantize(Decimal("0.01"))
    water = (weight_kg * assumptions.water_liters_per_kg_food).quantize(Decimal("0.01"))

    estimate = ImpactEstimate(
        donation_id=donation.id,
        assumption_set_id=assumptions.id,
        is_based_on_verified=verified_rec is not None,
        is_simulated=donation.is_demo or has_sim,
        estimated_meals=meals,
        estimated_co2e_kg=co2e,
        estimated_water_liters=water,
        calculation_details={
            "weight_kg_used": str(weight_kg),
            "assumption_version": assumptions.version_code,
            "source_citation": assumptions.source_citation,
        },
    )
    db.add(estimate)
    db.add(
        AuditEvent(
            entity_type="impact_estimate",
            entity_id=donation.id,
            action="impact_estimate_computed",
            actor_type="user",
            actor_user_id=current.user.id,
            after_state={"assumption_version": assumptions.version_code, "is_simulated": estimate.is_simulated},
        )
    )
    await db.commit()
    await db.refresh(estimate)
    return estimate


def _date_bounds(start_date: date | None, end_date: date | None) -> tuple[datetime | None, datetime | None]:
    start_dt = datetime.combine(start_date, time.min, tzinfo=timezone.utc) if start_date else None
    end_dt = datetime.combine(end_date, time.max, tzinfo=timezone.utc) if end_date else None
    return start_dt, end_dt


async def get_impact_summary(
    db: AsyncSession,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> ImpactAnalyticsSummaryResponse:
    start_dt, end_dt = _date_bounds(start_date, end_date)
    limitations: list[str] = []

    # 1. Real donations (exclude is_demo=True)
    don_filters = [Donation.is_demo.is_(False)]
    if start_dt:
        don_filters.append(Donation.created_at >= start_dt)
    if end_dt:
        don_filters.append(Donation.created_at <= end_dt)

    real_don_row = (
        await db.execute(
            select(
                func.count(Donation.id),
                func.coalesce(func.sum(Donation.total_estimated_weight_kg), Decimal("0.00")),
            ).where(*don_filters)
        )
    ).one()

    status_rows = (
        await db.execute(
            select(Donation.status, func.count(Donation.id))
            .where(*don_filters)
            .group_by(Donation.status)
        )
    ).all()
    donations_by_status = {row[0]: int(row[1]) for row in status_rows}

    verified_ngo_count = (
        await db.execute(select(func.count(NgoProfile.id)).where(NgoProfile.is_verified.is_(True)))
    ).scalar_one()

    # 2. Verified distributions (strictly non-demo, non-simulated, counts_toward_verified_metrics=True)
    vd_filters = [
        DistributionVerification.counts_toward_verified_metrics.is_(True),
        Donation.is_demo.is_(False),
    ]
    if start_dt:
        vd_filters.append(VerifiedDistribution.distributed_at >= start_dt)
    if end_dt:
        vd_filters.append(VerifiedDistribution.distributed_at <= end_dt)

    vd_row = (
        await db.execute(
            select(
                func.count(VerifiedDistribution.id),
                func.coalesce(func.sum(VerifiedDistribution.verified_weight_kg), Decimal("0.00")),
                func.coalesce(func.sum(VerifiedDistribution.beneficiaries_reached), 0),
                func.count(func.distinct(VerifiedDistribution.ngo_profile_id)),
            )
            .join(DistributionVerification, DistributionVerification.id == VerifiedDistribution.verification_id)
            .join(Donation, Donation.id == VerifiedDistribution.donation_id)
            .where(*vd_filters)
        )
    ).one()

    verified_deliveries = (
        await db.execute(
            select(func.count(func.distinct(DistributionVerification.assignment_id)))
            .join(VerifiedDistribution, VerifiedDistribution.verification_id == DistributionVerification.id)
            .join(Donation, Donation.id == VerifiedDistribution.donation_id)
            .where(*vd_filters, DistributionVerification.assignment_id.is_not(None))
        )
    ).scalar_one()

    assumptions = await list_assumption_sets(db)
    verified_meals: Decimal | None = None
    verified_meals_ver: str | None = None
    if assumptions and vd_row[1] > 0:
        first_set = assumptions[0]
        verified_meals = (vd_row[1] / first_set.kg_per_meal).quantize(Decimal("0.01"))
        verified_meals_ver = first_set.version_code
    elif not assumptions:
        limitations.append("No active impact_assumption_sets configured; meal conversion cannot be computed.")
    if int(vd_row[0]) == 0:
        limitations.append("No verified real-world distributions recorded in the selected range.")

    # 3. Estimated impact: separate real vs simulated
    est_filters_real = [ImpactEstimate.is_simulated.is_(False)]
    est_filters_sim = [ImpactEstimate.is_simulated.is_(True)]
    if start_dt:
        est_filters_real.append(ImpactEstimate.created_at >= start_dt)
        est_filters_sim.append(ImpactEstimate.created_at >= start_dt)
    if end_dt:
        est_filters_real.append(ImpactEstimate.created_at <= end_dt)
        est_filters_sim.append(ImpactEstimate.created_at <= end_dt)

    real_est = (
        await db.execute(
            select(
                func.coalesce(func.sum(ImpactEstimate.estimated_meals), Decimal("0.00")),
                func.coalesce(func.sum(ImpactEstimate.estimated_co2e_kg), Decimal("0.00")),
                func.coalesce(func.sum(ImpactEstimate.estimated_water_liters), Decimal("0.00")),
            ).where(*est_filters_real)
        )
    ).one()

    sim_est = (
        await db.execute(
            select(
                func.coalesce(func.sum(ImpactEstimate.estimated_meals), Decimal("0.00")),
                func.coalesce(func.sum(ImpactEstimate.estimated_co2e_kg), Decimal("0.00")),
                func.coalesce(func.sum(ImpactEstimate.estimated_water_liters), Decimal("0.00")),
            ).where(*est_filters_sim)
        )
    ).one()

    used_versions = list(
        (
            await db.execute(
                select(ImpactAssumptionSet.version_code)
                .join(ImpactEstimate, ImpactEstimate.assumption_set_id == ImpactAssumptionSet.id)
                .distinct()
            )
        )
        .scalars()
        .all()
    )

    # 4. Simulated activity counters
    demo_donations = (
        await db.execute(select(func.count(Donation.id)).where(Donation.is_demo.is_(True)))
    ).scalar_one()
    sim_assignments = (
        await db.execute(
            select(func.count(TransportAssignment.id)).where(TransportAssignment.execution_mode == "simulation")
        )
    ).scalar_one()
    sim_deliveries = (
        await db.execute(
            select(func.count(TransportAssignment.id)).where(
                TransportAssignment.execution_mode == "simulation",
                TransportAssignment.status == "delivered",
            )
        )
    ).scalar_one()
    sim_weight = (
        await db.execute(
            select(func.coalesce(func.sum(Donation.total_estimated_weight_kg), Decimal("0.00")))
            .join(TransportAssignment, TransportAssignment.donation_id == Donation.id)
            .where(TransportAssignment.execution_mode == "simulation")
        )
    ).scalar_one()
    sim_records = (await db.execute(select(func.count(TransportSimulationRecord.id)))).scalar_one()

    # 5. Category breakdown for real donations
    cat_rows = (
        await db.execute(
            select(
                FoodCategory.code,
                FoodCategory.name,
                func.count(DonationItem.id),
                func.coalesce(func.sum(DonationItem.estimated_weight_kg), Decimal("0.00")),
            )
            .join(DonationItem, DonationItem.food_category_id == FoodCategory.id)
            .join(Donation, Donation.id == DonationItem.donation_id)
            .where(*don_filters)
            .group_by(FoodCategory.code, FoodCategory.name)
            .order_by(func.sum(DonationItem.estimated_weight_kg).desc())
        )
    ).all()

    # 6. Time series (grouped by day from verified_distributions)
    ts_rows = (
        await db.execute(
            select(
                func.date(VerifiedDistribution.distributed_at).label("d"),
                func.coalesce(func.sum(VerifiedDistribution.verified_weight_kg), Decimal("0.00")),
            )
            .join(DistributionVerification, DistributionVerification.id == VerifiedDistribution.verification_id)
            .join(Donation, Donation.id == VerifiedDistribution.donation_id)
            .where(*vd_filters)
            .group_by(func.date(VerifiedDistribution.distributed_at))
            .order_by(func.date(VerifiedDistribution.distributed_at))
        )
    ).all()

    return ImpactAnalyticsSummaryResponse(
        start_date=start_date,
        end_date=end_date,
        total_real_donations=int(real_don_row[0]),
        total_real_estimated_weight_kg=real_don_row[1],
        donations_by_status=donations_by_status,
        verified_ngo_count=int(verified_ngo_count),
        verified_distributions=VerifiedDistributionSummary(
            total_verified_distributions=int(vd_row[0]),
            total_verified_deliveries=int(verified_deliveries),
            total_verified_weight_kg=vd_row[1],
            total_beneficiaries_reached=int(vd_row[2]),
            participating_verified_ngos=int(vd_row[3]),
            verified_meals_supported=verified_meals,
            verified_meals_assumption_version=verified_meals_ver,
        ),
        estimated_impact=EstimatedImpactSummary(
            real_estimated_meals=real_est[0],
            real_estimated_co2e_kg=real_est[1],
            real_estimated_water_liters=real_est[2],
            simulated_estimated_meals=sim_est[0],
            simulated_estimated_co2e_kg=sim_est[1],
            simulated_estimated_water_liters=sim_est[2],
            assumption_sets_used=used_versions,
        ),
        simulated_activity=SimulatedActivitySummary(
            demo_donations_count=int(demo_donations),
            simulated_assignments_count=int(sim_assignments),
            simulated_deliveries_count=int(sim_deliveries),
            simulated_weight_kg=sim_weight,
            simulation_records_count=int(sim_records),
        ),
        rescued_over_time=[
            TimeSeriesImpactPoint(
                date=row[0],
                verified_weight_kg=row[1],
                estimated_meals=Decimal("0.00"),
                simulated_deliveries=0,
            )
            for row in ts_rows
        ],
        by_food_category=[
            CategoryImpactItem(
                category_code=r[0],
                category_name=r[1],
                item_count=int(r[2]),
                estimated_weight_kg=r[3],
            )
            for r in cat_rows
        ],
        data_limitations=limitations,
        generated_at=datetime.now(timezone.utc),
    )


async def list_ngo_impact(
    db: AsyncSession, current: AuthenticatedUser
) -> list[NgoImpactItem]:
    stmt = (
        select(
            NgoProfile.id,
            NgoProfile.organisation_id,
            NgoProfile.ngo_type,
            NgoProfile.is_verified,
            func.count(VerifiedDistribution.id),
            func.coalesce(func.sum(VerifiedDistribution.verified_weight_kg), Decimal("0.00")),
            func.coalesce(func.sum(VerifiedDistribution.beneficiaries_reached), 0),
        )
        .outerjoin(VerifiedDistribution, VerifiedDistribution.ngo_profile_id == NgoProfile.id)
        .group_by(NgoProfile.id, NgoProfile.organisation_id, NgoProfile.ngo_type, NgoProfile.is_verified)
        .order_by(func.coalesce(func.sum(VerifiedDistribution.verified_weight_kg), Decimal("0.00")).desc())
    )
    if not current.has_any_role("admin", "operator", "verifier", "human_reviewer"):
        org_ids = await get_user_organisation_ids(db, current.user.id)
        if not org_ids:
            return []
        stmt = stmt.where(NgoProfile.organisation_id.in_(org_ids))

    rows = (await db.execute(stmt)).all()
    return [
        NgoImpactItem(
            ngo_profile_id=r[0],
            organisation_id=r[1],
            ngo_type=r[2],
            is_verified=r[3],
            verified_distribution_count=int(r[4]),
            verified_weight_kg=r[5],
            beneficiaries_reached=int(r[6]),
        )
        for r in rows
    ]


async def list_impact_estimates(
    db: AsyncSession, *, limit: int = 20, offset: int = 0
) -> tuple[list[ImpactEstimate], int]:
    total = (await db.execute(select(func.count(ImpactEstimate.id)))).scalar_one()
    rows = (
        await db.execute(select(ImpactEstimate).order_by(ImpactEstimate.created_at.desc()).limit(limit).offset(offset))
    ).scalars().all()
    return list(rows), int(total)


async def render_impact_csv_report(
    db: AsyncSession,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> str:
    summary = await get_impact_summary(db, start_date=start_date, end_date=end_date)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Category", "Metric", "Value", "Unit / Notes"])
    writer.writerow(["Metadata", "Start Date", str(start_date or "All"), "UTC"])
    writer.writerow(["Metadata", "End Date", str(end_date or "All"), "UTC"])
    writer.writerow(["Metadata", "Generated At", summary.generated_at.isoformat(), "UTC"])

    vd = summary.verified_distributions
    writer.writerow(["Verified Impact", "Verified Food Rescued", str(vd.total_verified_weight_kg), "kg"])
    writer.writerow(["Verified Impact", "Verified Distributions", str(vd.total_verified_distributions), "count"])
    writer.writerow(["Verified Impact", "Verified Deliveries", str(vd.total_verified_deliveries), "count"])
    writer.writerow(["Verified Impact", "Participating Verified NGOs", str(vd.participating_verified_ngos), "count"])
    writer.writerow(
        [
            "Verified Impact",
            "Verified Meals Supported",
            str(vd.verified_meals_supported) if vd.verified_meals_supported is not None else "Unavailable",
            f"Assumption: {vd.verified_meals_assumption_version or 'None configured'}",
        ]
    )

    est = summary.estimated_impact
    writer.writerow(["Estimated Impact (Real)", "Estimated Meals", str(est.real_estimated_meals), "meals"])
    writer.writerow(["Estimated Impact (Real)", "Estimated CO2e Avoided", str(est.real_estimated_co2e_kg), "kg CO2e"])
    writer.writerow(["Estimated Impact (Real)", "Estimated Water Saved", str(est.real_estimated_water_liters), "liters"])

    sim = summary.simulated_activity
    writer.writerow(["Simulated Activity (SIMULATION)", "Simulated Assignments", str(sim.simulated_assignments_count), "SIMULATION"])
    writer.writerow(["Simulated Activity (SIMULATION)", "Simulated Deliveries", str(sim.simulated_deliveries_count), "SIMULATION"])
    writer.writerow(["Simulated Activity (SIMULATION)", "Simulated Weight", str(sim.simulated_weight_kg), "kg (SIMULATION)"])
    writer.writerow(["Simulated Activity (SIMULATION)", "Simulated Estimated Meals", str(est.simulated_estimated_meals), "meals (SIMULATION)"])
    return buf.getvalue()
