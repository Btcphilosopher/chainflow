"""Contract management API routes."""
import json
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models import User, ShipmentContract
from backend.auth import require_user, get_current_user
from backend.contracts import (
    create_contract, get_contract, list_contracts,
    add_signature, update_milestone, add_location_update,
)
from backend.ai_engine import (
    analyze_shipment_risk, optimize_route, get_ai_recommendations,
    detect_anomalies, forecast_demand,
)
from backend.payments import create_payment_invoice, ln_node, btc_node

router = APIRouter(prefix="/api/contracts", tags=["contracts"])


class MilestoneIn(BaseModel):
    title: str
    description: str | None = None
    location: str | None = None
    lat: float | None = None
    lon: float | None = None
    payment_pct: float = 0.0
    auto_approve: bool = False
    approval_condition: str | None = None
    required_approvers: int = 1
    evidence_required: bool = False
    evidence_description: str | None = None
    estimated_date: datetime | None = None


class PartyIn(BaseModel):
    user_id: str
    role: str
    payment_share_pct: float = 0.0
    approval_required: bool = True


class CreateContractRequest(BaseModel):
    title: str
    origin: str
    destination: str
    transport_mode: str = "multimodal"
    cargo_description: str = ""
    cargo_weight_kg: float | None = None
    cargo_value_usd: float | None = None
    payment_method: str = "lightning"
    estimated_departure: datetime | None = None
    estimated_arrival: datetime | None = None
    milestones: list[MilestoneIn] = []
    parties: list[PartyIn] = []
    conditions: list | None = None
    incoterms: str | None = None
    origin_lat: float | None = None
    origin_lon: float | None = None
    destination_lat: float | None = None
    destination_lon: float | None = None


class SignatureIn(BaseModel):
    signature_hex: str
    public_key_hex: str


class MilestoneUpdateIn(BaseModel):
    status: str
    notes: str | None = None
    evidence_hash: str | None = None
    lat: float | None = None
    lon: float | None = None


class LocationIn(BaseModel):
    lat: float
    lon: float
    speed_knots: float | None = None
    location_name: str | None = None
    carrier_name: str | None = None
    tracking_ref: str | None = None
    temperature_c: float | None = None
    humidity_pct: float | None = None


def _contract_summary(c: ShipmentContract) -> dict:
    return {
        "id": c.id,
        "contract_number": c.contract_number,
        "title": c.title,
        "status": c.status,
        "origin": c.origin_location,
        "destination": c.destination_location,
        "transport_mode": c.transport_mode,
        "cargo_description": c.cargo_description,
        "cargo_value_usd": c.cargo_value_usd,
        "total_value_btc": c.total_value_btc,
        "payment_method": c.payment_method,
        "risk_level": c.risk_level,
        "risk_score": c.risk_score,
        "ai_summary": c.ai_summary,
        "ai_recommendations": c.get_recommendations(),
        "predicted_delay_hours": c.predicted_delay_hours,
        "progress_pct": c.progress_pct,
        "estimated_departure": c.estimated_departure,
        "estimated_arrival": c.estimated_arrival,
        "actual_departure": c.actual_departure,
        "actual_arrival": c.actual_arrival,
        "contract_hash": c.contract_hash,
        "escrow_address": c.escrow_address,
        "required_signatures": c.required_signatures,
        "collected_signatures": c.collected_signatures,
        "incoterms": c.incoterms,
        "created_at": c.created_at,
        "milestones": [
            {
                "id": m.id, "sequence": m.sequence, "title": m.title,
                "description": m.description, "status": m.status,
                "location": m.location, "lat": m.lat, "lon": m.lon,
                "payment_pct": m.payment_pct,
                "payment_amount_btc": m.payment_amount_btc,
                "payment_triggered": m.payment_triggered,
                "estimated_date": m.estimated_date,
                "actual_date": m.actual_date,
                "delay_hours": m.delay_hours,
            }
            for m in (c.milestones or [])
        ],
        "parties": [
            {
                "id": p.id, "user_id": p.user_id, "role": p.role,
                "payment_share_pct": p.payment_share_pct,
                "approval_required": p.approval_required,
                "approved": p.approved,
                "user": {
                    "username": p.user.username, "full_name": p.user.full_name,
                    "company": p.user.company, "role": p.user.role,
                } if p.user else None,
            }
            for p in (c.parties or [])
        ],
        "payments": [
            {
                "id": p.id, "method": p.method, "status": p.status,
                "amount_sats": p.amount_sats, "amount_usd": p.amount_usd,
                "tx_id": p.tx_id, "ln_invoice": p.ln_invoice,
                "confirmed_at": p.confirmed_at,
            }
            for p in (c.payments or [])
        ],
        "signatures": [
            {
                "id": s.id, "signer_id": s.signer_id,
                "verified": s.verified, "signed_at": s.signed_at,
            }
            for s in (c.signatures or [])
        ],
    }


@router.post("/")
async def create(
    req: CreateContractRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    milestone_data = [m.model_dump() for m in req.milestones]
    party_data = [p.model_dump() for p in req.parties]
    # Add creator as a party if not already included
    if not any(p["user_id"] == user.id for p in party_data):
        party_data.insert(0, {"user_id": user.id, "role": user.role, "payment_share_pct": 0.0, "approval_required": True})

    contract = await create_contract(
        db=db, creator_id=user.id,
        title=req.title, origin=req.origin, destination=req.destination,
        transport_mode=req.transport_mode, cargo_description=req.cargo_description,
        cargo_weight_kg=req.cargo_weight_kg, cargo_value_usd=req.cargo_value_usd,
        payment_method=req.payment_method,
        estimated_departure=req.estimated_departure,
        estimated_arrival=req.estimated_arrival,
        milestone_data=milestone_data, party_data=party_data,
        conditions=req.conditions, incoterms=req.incoterms,
        origin_lat=req.origin_lat, origin_lon=req.origin_lon,
        destination_lat=req.destination_lat, destination_lon=req.destination_lon,
    )
    await db.commit()
    await db.refresh(contract)
    return _contract_summary(await get_contract(db, contract.id))


@router.get("/")
async def list_all(
    status: Optional[str] = Query(None),
    limit: int = Query(50, le=200),
    offset: int = Query(0),
    db: AsyncSession = Depends(get_db),
    user: Optional[User] = Depends(get_current_user),
):
    contracts = await list_contracts(db, status=status, limit=limit, offset=offset)
    return [_contract_summary(c) for c in contracts]


@router.get("/{contract_id}")
async def get_one(contract_id: str, db: AsyncSession = Depends(get_db)):
    contract = await get_contract(db, contract_id)
    if not contract:
        raise HTTPException(404, "Contract not found")
    return _contract_summary(contract)


@router.post("/{contract_id}/sign")
async def sign(
    contract_id: str,
    body: SignatureIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    sig, activated = await add_signature(
        db, contract_id, user.id, body.signature_hex, body.public_key_hex
    )
    await db.commit()
    return {
        "signature_id": sig.id,
        "verified": sig.verified,
        "contract_activated": activated,
        "message": "Contract activated!" if activated else "Signature recorded.",
    }


@router.patch("/{contract_id}/milestones/{milestone_id}")
async def update_ms(
    contract_id: str,
    milestone_id: str,
    body: MilestoneUpdateIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    ms = await update_milestone(
        db, contract_id, milestone_id, user.id,
        body.status, body.notes, body.evidence_hash, body.lat, body.lon,
    )
    await db.commit()
    return {"milestone_id": ms.id, "status": ms.status, "delay_hours": ms.delay_hours,
            "payment_triggered": ms.payment_triggered}


@router.post("/{contract_id}/location")
async def post_location(
    contract_id: str,
    body: LocationIn,
    db: AsyncSession = Depends(get_db),
):
    upd = await add_location_update(
        db, contract_id, body.lat, body.lon,
        body.speed_knots, body.location_name, body.carrier_name,
        body.tracking_ref, body.temperature_c, body.humidity_pct,
    )
    await db.commit()
    return {"id": upd.id, "recorded_at": upd.recorded_at}


@router.get("/{contract_id}/ai-recommendations")
async def ai_recs(contract_id: str, db: AsyncSession = Depends(get_db)):
    contract = await get_contract(db, contract_id)
    if not contract:
        raise HTTPException(404, "Contract not found")
    recs = await get_ai_recommendations(
        {"origin": contract.origin_location, "destination": contract.destination_location,
         "cargo": contract.cargo_description, "value_usd": contract.cargo_value_usd},
        contract.status.value,
    )
    return {"recommendations": recs}


@router.post("/ai/risk-analysis")
async def risk_analysis(payload: dict, db: AsyncSession = Depends(get_db)):
    return await analyze_shipment_risk(payload)


@router.post("/ai/optimize-route")
async def route_opt(payload: dict, db: AsyncSession = Depends(get_db)):
    return await optimize_route(
        payload.get("origin", ""), payload.get("destination", ""),
        payload.get("transport_mode", "multimodal"),
        payload.get("cargo_type", "general"),
        payload.get("priority", "balanced"),
    )


@router.get("/blockchain/status")
async def blockchain_status():
    ln_info = await ln_node.get_node_info()
    btc_info = await btc_node.get_blockchain_info()
    return {"lightning": ln_info, "bitcoin": btc_info, "demo_mode": True}
