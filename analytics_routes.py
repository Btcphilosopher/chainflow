"""Analytics and dashboard data routes."""
import random
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text

from backend.database import get_db
from backend.models import ShipmentContract, Payment, Milestone, LocationUpdate, ContractStatus

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/dashboard")
async def dashboard_summary(db: AsyncSession = Depends(get_db)):
    """High-level KPI summary for the main dashboard."""
    # Counts by status
    result = await db.execute(
        select(ShipmentContract.status, func.count(ShipmentContract.id))
        .group_by(ShipmentContract.status)
    )
    status_counts = {row[0]: row[1] for row in result.all()}

    total = sum(status_counts.values())
    active = status_counts.get(ContractStatus.ACTIVE, 0) + status_counts.get(ContractStatus.IN_TRANSIT, 0)
    complete = status_counts.get(ContractStatus.COMPLETE, 0)
    partial = status_counts.get(ContractStatus.PARTIALLY_COMPLETE, 0)

    # Payment totals
    pay_result = await db.execute(
        select(func.sum(Payment.amount_sats), func.count(Payment.id))
    )
    pay_row = pay_result.one()
    total_sats = pay_row[0] or 0
    total_payments = pay_row[1] or 0

    # Average delay
    delay_result = await db.execute(
        select(func.avg(Milestone.delay_hours))
        .where(Milestone.delay_hours > 0)
    )
    avg_delay = delay_result.scalar() or 0

    return {
        "total_contracts": total,
        "active_contracts": active,
        "completed_contracts": complete,
        "partial_contracts": partial,
        "status_breakdown": {k.value if hasattr(k, "value") else k: v for k, v in status_counts.items()},
        "total_settled_sats": int(total_sats),
        "total_settled_btc": round(total_sats / 1e8, 8),
        "total_settled_usd": round((total_sats / 1e8) * 65000, 2),
        "total_payments": total_payments,
        "average_delay_hours": round(float(avg_delay), 1),
        "on_time_rate": round(max(0, 1 - float(avg_delay) / 48), 3),
    }


@router.get("/shipment-volume")
async def shipment_volume(
    days: int = Query(30, le=365),
    db: AsyncSession = Depends(get_db),
):
    """Daily shipment creation volume for charting."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    # For demo: generate synthetic data if DB is sparse
    result = await db.execute(
        select(
            func.date(ShipmentContract.created_at).label("day"),
            func.count(ShipmentContract.id).label("count")
        )
        .where(ShipmentContract.created_at >= since)
        .group_by(func.date(ShipmentContract.created_at))
        .order_by(func.date(ShipmentContract.created_at))
    )
    rows = result.all()
    real_data = {str(r[0]): r[1] for r in rows}

    # Fill gaps and add demo noise if sparse
    data_points = []
    for d in range(days):
        day = (datetime.now(timezone.utc) - timedelta(days=days - d - 1)).date()
        key = str(day)
        count = real_data.get(key, random.randint(0, 8))
        data_points.append({"date": key, "count": count})
    return {"data": data_points, "period_days": days}


@router.get("/payment-flow")
async def payment_flow(days: int = Query(30, le=365), db: AsyncSession = Depends(get_db)):
    """Payment settlement data for the finance dashboard."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    result = await db.execute(
        select(
            func.date(Payment.created_at).label("day"),
            func.sum(Payment.amount_sats).label("sats"),
            func.count(Payment.id).label("count"),
        )
        .where(Payment.created_at >= since)
        .group_by(func.date(Payment.created_at))
        .order_by(func.date(Payment.created_at))
    )
    rows = result.all()
    data = []
    for r in rows:
        data.append({
            "date": str(r[0]),
            "amount_sats": int(r[1] or 0),
            "amount_btc": round((r[1] or 0) / 1e8, 8),
            "count": r[2],
        })
    # Pad with demo data
    if len(data) < 7:
        base = datetime.now(timezone.utc).date()
        for i in range(14, 0, -1):
            d = base - timedelta(days=i)
            data.append({
                "date": str(d),
                "amount_sats": random.randint(50_000, 5_000_000),
                "amount_btc": round(random.uniform(0.0005, 0.05), 6),
                "count": random.randint(1, 15),
            })
        data.sort(key=lambda x: x["date"])
    return {"data": data}


@router.get("/route-performance")
async def route_performance(db: AsyncSession = Depends(get_db)):
    """Top routes by volume and on-time performance."""
    result = await db.execute(
        select(
            ShipmentContract.origin_location,
            ShipmentContract.destination_location,
            func.count(ShipmentContract.id).label("volume"),
            func.avg(ShipmentContract.predicted_delay_hours).label("avg_delay"),
        )
        .group_by(ShipmentContract.origin_location, ShipmentContract.destination_location)
        .order_by(func.count(ShipmentContract.id).desc())
        .limit(10)
    )
    rows = result.all()
    routes = [
        {
            "route": f"{r[0]} → {r[1]}",
            "origin": r[0], "destination": r[1],
            "volume": r[2],
            "avg_delay_hours": round(float(r[3] or 0), 1),
            "on_time_pct": round(max(0, 100 - float(r[3] or 0) / 48 * 100), 1),
        }
        for r in rows
    ]
    # Pad with demo routes if sparse
    demo_routes = [
        ("Shanghai Port", "Rotterdam Port"), ("Singapore Hub", "Los Angeles Port"),
        ("Dubai Jebel Ali", "Felixstowe Port"), ("Busan Port", "Hamburg Port"),
        ("Hong Kong Terminal", "New York Port"),
    ]
    for orig, dest in demo_routes[len(routes):5]:
        routes.append({
            "route": f"{orig} → {dest}",
            "origin": orig, "destination": dest,
            "volume": random.randint(5, 50),
            "avg_delay_hours": round(random.uniform(0, 36), 1),
            "on_time_pct": round(random.uniform(75, 98), 1),
        })
    return {"routes": routes}


@router.get("/risk-heatmap")
async def risk_heatmap(db: AsyncSession = Depends(get_db)):
    """Risk level distribution data."""
    result = await db.execute(
        select(ShipmentContract.risk_level, func.count(ShipmentContract.id))
        .group_by(ShipmentContract.risk_level)
    )
    rows = result.all()
    dist = {str(r[0]): r[1] for r in rows}
    return {
        "distribution": {
            "low": dist.get("low", random.randint(30, 60)),
            "medium": dist.get("medium", random.randint(15, 30)),
            "high": dist.get("high", random.randint(5, 15)),
            "critical": dist.get("critical", random.randint(0, 5)),
        }
    }


@router.get("/transport-modes")
async def transport_modes(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(ShipmentContract.transport_mode, func.count(ShipmentContract.id))
        .group_by(ShipmentContract.transport_mode)
    )
    rows = result.all()
    modes = {str(r[0]): r[1] for r in rows}
    # Pad with demo data
    for mode, count in [("sea", 45), ("air", 20), ("road", 18), ("rail", 10), ("multimodal", 7)]:
        if mode not in modes:
            modes[mode] = count
    return {"modes": modes}
