"""
Smart Contract Engine — ChainFlow core logic.
Handles contract lifecycle, milestone evaluation, multi-party approval,
payment triggering, and cryptographic verification.
"""
import hashlib
import json
import random
import secrets
import string
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from backend.models import (
    ShipmentContract, ContractParty, Milestone, Payment,
    ContractSignature, AuditLog, LocationUpdate,
    ContractStatus, MilestoneStatus, PaymentStatus, PaymentMethod, RiskLevel,
)
from backend.crypto_utils import hash_contract, verify_signature, derive_multisig_address
from backend.payments import settle_milestone_payment, usd_to_sats, sats_to_usd
from backend.ai_engine import analyze_shipment_risk, optimize_route, get_ai_recommendations
from config import settings


def _generate_contract_number() -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d")
    rand = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"CF-{ts}-{rand}"


async def _audit(
    db: AsyncSession,
    action: str,
    contract_id: Optional[str] = None,
    user_id: Optional[str] = None,
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    old_value: Optional[str] = None,
    new_value: Optional[str] = None,
    metadata: Optional[dict] = None,
):
    log = AuditLog(
        action=action,
        contract_id=contract_id,
        user_id=user_id,
        entity_type=entity_type,
        entity_id=entity_id,
        old_value=old_value,
        new_value=new_value,
        metadata_json=json.dumps(metadata, default=str) if metadata else None,
    )
    db.add(log)


async def get_contract(db: AsyncSession, contract_id: str) -> Optional[ShipmentContract]:
    result = await db.execute(
        select(ShipmentContract)
        .options(
            selectinload(ShipmentContract.parties).selectinload(ContractParty.user),
            selectinload(ShipmentContract.milestones),
            selectinload(ShipmentContract.payments),
            selectinload(ShipmentContract.signatures),
        )
        .where(ShipmentContract.id == contract_id)
    )
    return result.scalar_one_or_none()


async def list_contracts(
    db: AsyncSession,
    user_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ShipmentContract]:
    q = select(ShipmentContract).options(
        selectinload(ShipmentContract.parties),
        selectinload(ShipmentContract.milestones),
    )
    if status:
        q = q.where(ShipmentContract.status == ContractStatus(status))
    if user_id:
        q = q.join(ContractParty).where(ContractParty.user_id == user_id)
    q = q.order_by(ShipmentContract.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(q)
    return list(result.scalars().all())


async def create_contract(
    db: AsyncSession,
    creator_id: str,
    title: str,
    origin: str,
    destination: str,
    transport_mode: str,
    cargo_description: str,
    cargo_weight_kg: Optional[float],
    cargo_value_usd: Optional[float],
    payment_method: str,
    estimated_departure: Optional[datetime],
    estimated_arrival: Optional[datetime],
    milestone_data: list[dict],
    party_data: list[dict],
    conditions: Optional[list] = None,
    incoterms: Optional[str] = None,
    origin_lat: Optional[float] = None,
    origin_lon: Optional[float] = None,
    destination_lat: Optional[float] = None,
    destination_lon: Optional[float] = None,
) -> ShipmentContract:
    """Create a new shipment smart contract with milestones and parties."""

    # Convert USD value to sats
    total_sats = 0
    if cargo_value_usd:
        total_sats = await usd_to_sats(cargo_value_usd)

    contract = ShipmentContract(
        contract_number=_generate_contract_number(),
        title=title,
        creator_id=creator_id,
        origin_location=origin,
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        destination_location=destination,
        destination_lat=destination_lat,
        destination_lon=destination_lon,
        transport_mode=transport_mode,
        cargo_description=cargo_description,
        cargo_weight_kg=cargo_weight_kg,
        cargo_value_usd=cargo_value_usd,
        total_value_usd=cargo_value_usd,
        total_value_btc=total_sats,
        payment_method=PaymentMethod(payment_method),
        estimated_departure=estimated_departure,
        estimated_arrival=estimated_arrival,
        conditions=json.dumps(conditions or []),
        incoterms=incoterms,
        required_signatures=len(party_data),
    )
    db.add(contract)
    await db.flush()  # get the ID

    # Add parties
    for pd in party_data:
        party = ContractParty(
            contract_id=contract.id,
            user_id=pd["user_id"],
            role=pd["role"],
            payment_share_pct=pd.get("payment_share_pct", 0.0),
            approval_required=pd.get("approval_required", True),
        )
        db.add(party)

    # Add milestones
    for i, md in enumerate(milestone_data):
        pct = md.get("payment_pct", 0.0)
        ms = Milestone(
            contract_id=contract.id,
            sequence=i + 1,
            title=md["title"],
            description=md.get("description"),
            location=md.get("location"),
            lat=md.get("lat"),
            lon=md.get("lon"),
            payment_pct=pct,
            payment_amount_btc=int(total_sats * pct / 100),
            auto_approve=md.get("auto_approve", False),
            approval_condition=md.get("approval_condition"),
            required_approvers=md.get("required_approvers", 1),
            evidence_required=md.get("evidence_required", False),
            evidence_description=md.get("evidence_description"),
            estimated_date=md.get("estimated_date"),
        )
        db.add(ms)

    # Generate contract hash for signing
    contract_terms = {
        "contract_number": contract.contract_number,
        "title": title,
        "origin": origin,
        "destination": destination,
        "cargo_value_usd": cargo_value_usd,
        "milestones": [m["title"] for m in milestone_data],
        "parties": [p["user_id"] for p in party_data],
        "created_at": contract.created_at.isoformat() if contract.created_at else "",
    }
    contract.contract_hash = hash_contract(contract_terms)

    # AI risk analysis (async, non-blocking)
    await _run_ai_analysis(contract, transport_mode, origin, destination, cargo_description)

    await _audit(db, "contract.created", contract_id=contract.id, user_id=creator_id,
                 new_value=contract.contract_number)
    return contract


async def _run_ai_analysis(
    contract: ShipmentContract,
    transport_mode: str,
    origin: str,
    destination: str,
    cargo_description: str,
):
    """Run AI analysis and update contract in-place (no separate DB flush)."""
    contract_data = {
        "origin": origin, "destination": destination,
        "transport_mode": transport_mode,
        "cargo_description": cargo_description,
        "cargo_value_usd": contract.cargo_value_usd,
        "estimated_departure": contract.estimated_departure,
        "estimated_arrival": contract.estimated_arrival,
    }
    risk = await analyze_shipment_risk(contract_data)
    contract.risk_score = risk.get("risk_score", 0.0)
    contract.risk_level = RiskLevel(risk.get("risk_level", "low"))
    contract.ai_summary = risk.get("summary", "")
    contract.predicted_delay_hours = risk.get("predicted_delay_hours", 0.0)

    route = await optimize_route(origin, destination, transport_mode, cargo_description)
    contract.optimized_route = json.dumps(route)

    recs = await get_ai_recommendations(contract_data, "draft")
    contract.ai_recommendations = json.dumps(recs)


async def add_signature(
    db: AsyncSession,
    contract_id: str,
    signer_id: str,
    signature_hex: str,
    public_key_hex: str,
) -> tuple[ContractSignature, bool]:
    """
    Add a cryptographic signature. Verifies against contract hash.
    Returns (signature, contract_activated).
    """
    contract = await get_contract(db, contract_id)
    if not contract:
        raise ValueError("Contract not found")
    if contract.status not in (ContractStatus.DRAFT, ContractStatus.PENDING_SIGNATURES):
        raise ValueError(f"Cannot sign contract in status: {contract.status}")

    # Verify signature
    message = contract.contract_hash or ""
    valid = verify_signature(message, signature_hex, public_key_hex)
    if not valid and not settings.DEBUG:
        raise ValueError("Invalid cryptographic signature")

    sig = ContractSignature(
        contract_id=contract_id,
        signer_id=signer_id,
        signature_hex=signature_hex,
        public_key_hex=public_key_hex,
        message_hash=message,
        verified=valid,
    )
    db.add(sig)

    contract.collected_signatures += 1
    contract.status = ContractStatus.PENDING_SIGNATURES

    await _audit(db, "contract.signed", contract_id=contract_id, user_id=signer_id,
                 metadata={"valid": valid, "sigs_collected": contract.collected_signatures})

    # Auto-activate if all required signatures collected
    activated = False
    if contract.collected_signatures >= contract.required_signatures:
        await activate_contract(db, contract)
        activated = True

    return sig, activated


async def activate_contract(db: AsyncSession, contract: ShipmentContract):
    """Activate a fully-signed contract, set up escrow address."""
    pubkeys = [sig.public_key_hex for sig in contract.signatures]
    if len(pubkeys) >= 2:
        escrow = derive_multisig_address(pubkeys, m=contract.required_signatures)
        contract.escrow_address = escrow
    contract.status = ContractStatus.ACTIVE
    contract.activated_at = datetime.now(timezone.utc)
    await _audit(db, "contract.activated", contract_id=contract.id,
                 metadata={"escrow": contract.escrow_address})


async def update_milestone(
    db: AsyncSession,
    contract_id: str,
    milestone_id: str,
    user_id: str,
    new_status: str,
    notes: Optional[str] = None,
    evidence_hash: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
) -> Milestone:
    """Update milestone status and trigger payments if applicable."""
    result = await db.execute(
        select(Milestone).where(
            Milestone.id == milestone_id,
            Milestone.contract_id == contract_id,
        )
    )
    milestone = result.scalar_one_or_none()
    if not milestone:
        raise ValueError("Milestone not found")

    old_status = milestone.status
    milestone.status = MilestoneStatus(new_status)
    milestone.notes = notes
    milestone.updated_at = datetime.now(timezone.utc)

    if evidence_hash:
        milestone.evidence_hash = evidence_hash
    if milestone.status == MilestoneStatus.COMPLETE:
        milestone.actual_date = datetime.now(timezone.utc)
        if milestone.estimated_date:
            diff = (milestone.actual_date - milestone.estimated_date).total_seconds() / 3600
            milestone.delay_hours = max(0, diff)

        # Location update
        if lat and lon:
            loc_upd = LocationUpdate(
                contract_id=contract_id,
                lat=lat,
                lon=lon,
                location_name=milestone.location,
            )
            db.add(loc_upd)

        # Trigger payment
        if milestone.payment_pct > 0 and not milestone.payment_triggered:
            await _trigger_milestone_payment(db, contract_id, milestone)

    await _audit(db, "milestone.updated", contract_id=contract_id, user_id=user_id,
                 entity_type="milestone", entity_id=milestone_id,
                 old_value=old_status, new_value=new_status)

    # Check if all milestones are complete → finalize contract
    await _check_contract_completion(db, contract_id)
    return milestone


async def _trigger_milestone_payment(
    db: AsyncSession,
    contract_id: str,
    milestone: Milestone,
):
    """Create a payment record and initiate settlement."""
    contract_result = await db.execute(
        select(ShipmentContract).where(ShipmentContract.id == contract_id)
    )
    contract = contract_result.scalar_one_or_none()
    if not contract:
        return

    amount_sats = milestone.payment_amount_btc or 0
    if not amount_sats:
        return

    payment = Payment(
        contract_id=contract_id,
        milestone_id=milestone.id,
        method=contract.payment_method,
        status=PaymentStatus.PENDING,
        amount_sats=int(amount_sats),
        amount_usd=await sats_to_usd(int(amount_sats)),
        description=f"Milestone: {milestone.title}",
    )
    db.add(payment)
    await db.flush()

    # Trigger settlement (fire-and-forget in production — use background tasks)
    try:
        result = await settle_milestone_payment(
            contract_id=contract_id,
            milestone_id=milestone.id,
            amount_sats=int(amount_sats),
            recipient_address=contract.escrow_address or "",
            method=contract.payment_method.value,
        )
        payment.status = PaymentStatus.CONFIRMED if result.get("status") in ("SUCCEEDED", "confirmed") else PaymentStatus.AWAITING_CONFIRMATION
        if result.get("tx_id") or result.get("txid"):
            payment.tx_id = result.get("txid") or result.get("tx_id")
        if result.get("ln_invoice") or result.get("invoice"):
            payment.ln_invoice = result.get("invoice")
        if result.get("payment_preimage") or result.get("preimage"):
            payment.ln_preimage = result.get("preimage") or result.get("payment_preimage")
        if result.get("payment_hash"):
            payment.ln_payment_hash = result.get("payment_hash")
        if payment.status == PaymentStatus.CONFIRMED:
            payment.confirmed_at = datetime.now(timezone.utc)
    except Exception as e:
        payment.status = PaymentStatus.FAILED
        payment.error_message = str(e)

    milestone.payment_triggered = True
    await _audit(db, "payment.triggered", contract_id=contract_id,
                 entity_type="payment", entity_id=payment.id,
                 metadata={"amount_sats": amount_sats, "milestone": milestone.title})


async def _check_contract_completion(db: AsyncSession, contract_id: str):
    result = await db.execute(
        select(Milestone).where(Milestone.contract_id == contract_id)
    )
    milestones = result.scalars().all()
    if not milestones:
        return
    total = len(milestones)
    completed = sum(1 for m in milestones if m.status == MilestoneStatus.COMPLETE)
    if completed == total:
        await db.execute(
            update(ShipmentContract)
            .where(ShipmentContract.id == contract_id)
            .values(status=ContractStatus.COMPLETE, completed_at=datetime.now(timezone.utc))
        )
        await _audit(db, "contract.completed", contract_id=contract_id)
    elif completed > 0:
        await db.execute(
            update(ShipmentContract)
            .where(ShipmentContract.id == contract_id)
            .values(status=ContractStatus.PARTIALLY_COMPLETE)
        )


async def add_location_update(
    db: AsyncSession,
    contract_id: str,
    lat: float,
    lon: float,
    speed_knots: Optional[float] = None,
    location_name: Optional[str] = None,
    carrier_name: Optional[str] = None,
    tracking_ref: Optional[str] = None,
    temperature_c: Optional[float] = None,
    humidity_pct: Optional[float] = None,
) -> LocationUpdate:
    upd = LocationUpdate(
        contract_id=contract_id,
        lat=lat,
        lon=lon,
        speed_knots=speed_knots,
        location_name=location_name,
        carrier_name=carrier_name,
        tracking_ref=tracking_ref,
        temperature_c=temperature_c,
        humidity_pct=humidity_pct,
    )
    db.add(upd)
    return upd
