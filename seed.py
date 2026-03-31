"""
ChainFlow — Demo Data Seeder
Populates the database with realistic sample shipments, contracts, and users.
"""

import json
import random
import secrets
import hashlib
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from backend.models import (
    User, Shipment, Contract, Milestone, ContractParty, Payment,
    ShipmentEvent, AIInsight,
    ShipmentStatus, ContractStatus, MilestoneStatus, PartyRole,
    PaymentStatus, PaymentMethod
)
from backend.bitcoin_demo import generate_p2wpkh_address, generate_taproot_address, generate_txid, btc_to_sats


def _uid_short() -> str:
    return secrets.token_hex(4).upper()


DEMO_USERS = [
    {"username": "alice_chen",  "email": "alice@globalship.io",  "display_name": "Alice Chen",   "role": "operator"},
    {"username": "bob_nakamura","email": "bob@traderoute.net",   "display_name": "Bob Nakamura", "role": "supplier"},
    {"username": "carol_osei",  "email": "carol@carigocorp.com", "display_name": "Carol Osei",   "role": "transporter"},
    {"username": "david_petrov","email": "david@eurodist.eu",    "display_name": "David Petrov", "role": "distributor"},
    {"username": "emma_santos", "email": "emma@portlogix.br",    "display_name": "Emma Santos",  "role": "customs"},
    {"username": "admin",       "email": "admin@chainflow.io",   "display_name": "ChainFlow Admin", "role": "admin"},
]

DEMO_SHIPMENTS = [
    {
        "description": "Automotive parts — BMW production line supplies",
        "origin": "Shanghai", "destination": "Hamburg",
        "cargo_type": "AUTOMOTIVE", "weight_kg": 18_400, "volume_m3": 42.5,
        "value_usd": 320_000, "priority": "EXPRESS",
        "status": ShipmentStatus.IN_TRANSIT,
        "current_location": "Port Said, Egypt",
        "current_lat": 31.26, "current_lng": 32.30,
        "delay_risk_score": 0.61,
    },
    {
        "description": "Consumer electronics — Q4 inventory replenishment",
        "origin": "Busan", "destination": "Los Angeles",
        "cargo_type": "ELECTRONICS", "weight_kg": 8_200, "volume_m3": 28.0,
        "value_usd": 1_450_000, "priority": "STANDARD",
        "status": ShipmentStatus.REGISTERED,
        "current_location": "Busan Port, South Korea",
        "current_lat": 35.10, "current_lng": 129.04,
        "delay_risk_score": 0.22,
    },
    {
        "description": "Pharmaceutical cold chain — vaccines (2-8°C)",
        "origin": "Singapore", "destination": "Mumbai",
        "cargo_type": "PHARMA", "weight_kg": 1_100, "volume_m3": 4.2,
        "value_usd": 880_000, "priority": "EXPRESS",
        "status": ShipmentStatus.AT_CUSTOMS,
        "current_location": "JNPT Customs, Mumbai",
        "current_lat": 18.93, "current_lng": 72.84,
        "delay_risk_score": 0.78,
    },
    {
        "description": "Luxury goods — Swiss watches & precision instruments",
        "origin": "Rotterdam", "destination": "New York",
        "cargo_type": "LUXURY", "weight_kg": 420, "volume_m3": 3.5,
        "value_usd": 2_100_000, "priority": "EXPRESS",
        "status": ShipmentStatus.IN_TRANSIT,
        "current_location": "Mid-Atlantic",
        "current_lat": 45.12, "current_lng": -35.67,
        "delay_risk_score": 0.18,
    },
    {
        "description": "Agricultural commodities — Soybean futures delivery",
        "origin": "Santos", "destination": "Shanghai",
        "cargo_type": "AGRICULTURAL", "weight_kg": 52_000, "volume_m3": 180.0,
        "value_usd": 95_000, "priority": "ECONOMY",
        "status": ShipmentStatus.DELAYED,
        "current_location": "Port of Santos, Brazil",
        "current_lat": -23.94, "current_lng": -46.31,
        "delay_risk_score": 0.84,
    },
    {
        "description": "Industrial machinery — CNC milling equipment",
        "origin": "Hamburg", "destination": "Dubai",
        "cargo_type": "MACHINERY", "weight_kg": 31_200, "volume_m3": 95.0,
        "value_usd": 560_000, "priority": "STANDARD",
        "status": ShipmentStatus.DELIVERED,
        "current_location": "Jebel Ali Port, Dubai",
        "current_lat": 25.01, "current_lng": 55.06,
        "delay_risk_score": 0.08,
    },
]

MILESTONE_TEMPLATES = {
    "standard": [
        {"title": "Cargo Loaded — Port of Origin",       "payment_pct": 10, "due_days": 2},
        {"title": "Vessel Departure Confirmed",           "payment_pct": 15, "due_days": 3},
        {"title": "Midpoint Check — Transshipment Hub",  "payment_pct": 25, "due_days": 15},
        {"title": "Destination Port Arrival",            "payment_pct": 30, "due_days": 28},
        {"title": "Customs Clearance Complete",          "payment_pct": 10, "due_days": 32},
        {"title": "Final Delivery & Acceptance",         "payment_pct": 10, "due_days": 35},
    ],
    "express": [
        {"title": "Pickup & Manifest Confirmed",         "payment_pct": 20, "due_days": 1},
        {"title": "Airside Transfer / Departure Gate",   "payment_pct": 30, "due_days": 2},
        {"title": "Arrival & Ground Handling",           "payment_pct": 30, "due_days": 4},
        {"title": "Delivered — Signature Obtained",      "payment_pct": 20, "due_days": 5},
    ],
    "bulk": [
        {"title": "Charter Party Signed & NOR Tendered", "payment_pct": 5,  "due_days": 1},
        {"title": "Loading Complete — Bill of Lading",   "payment_pct": 25, "due_days": 7},
        {"title": "Open Sea — Master Certificate",       "payment_pct": 30, "due_days": 20},
        {"title": "Discharge Complete",                  "payment_pct": 25, "due_days": 42},
        {"title": "Final Survey & Release",              "payment_pct": 15, "due_days": 45},
    ],
}


async def seed_demo_data(db: AsyncSession) -> dict:
    """Seed the database with demo data. Idempotent — checks before inserting."""

    # Check if already seeded
    existing = await db.execute(select(User).limit(1))
    if existing.scalar_one_or_none():
        print("[Seed] Already seeded — skipping.")
        return {"status": "already_seeded"}

    print("[Seed] Seeding demo data...")
    created_users = []

    # ── Users ─────────────────────────────────────────────────────────────────
    for u in DEMO_USERS:
        pw_hash = hashlib.sha256(f"demo_{u['username']}".encode()).hexdigest()
        user = User(
            username=u["username"],
            email=u["email"],
            display_name=u["display_name"],
            role=u["role"],
            password_hash=pw_hash,
            btc_address=generate_taproot_address(u["username"]),
            ln_node_id=f"02{secrets.token_hex(32)}",
        )
        db.add(user)
        created_users.append(user)

    await db.flush()

    # ── Shipments ─────────────────────────────────────────────────────────────
    created_shipments = []
    for i, s in enumerate(DEMO_SHIPMENTS):
        tracking_id = f"CF-{2024 + i}-{_uid_short()}"
        dep_date    = datetime.utcnow() - timedelta(days=random.randint(3, 14))
        arr_est     = dep_date + timedelta(days=random.randint(14, 35))
        arr_actual  = arr_est + timedelta(days=random.randint(-2, 5))

        ship = Shipment(
            tracking_id=tracking_id,
            description=s["description"],
            origin=s["origin"],
            destination=s["destination"],
            cargo_type=s["cargo_type"],
            weight_kg=s["weight_kg"],
            volume_m3=s["volume_m3"],
            value_usd=s["value_usd"],
            priority=s["priority"],
            status=s["status"],
            current_location=s.get("current_location"),
            current_lat=s.get("current_lat"),
            current_lng=s.get("current_lng"),
            delay_risk_score=s.get("delay_risk_score", 0.2),
            estimated_departure=dep_date,
            actual_departure=dep_date,
            estimated_arrival=arr_est,
            actual_arrival=(arr_actual if s["status"] == ShipmentStatus.DELIVERED else None),
            ai_recommendations=json.dumps([
                "Monitor Red Sea routing for weather", "Customs pre-alert sent",
            ]),
        )
        db.add(ship)
        created_shipments.append(ship)

    await db.flush()

    # ── Contracts ─────────────────────────────────────────────────────────────
    created_contracts = []
    for i, ship in enumerate(created_shipments):
        value_btc = round(ship.value_usd / 65_432, 6)
        ms_template = MILESTONE_TEMPLATES["express"] if ship.priority == "EXPRESS" else MILESTONE_TEMPLATES["standard"]

        contract = Contract(
            title=f"SC-{ship.tracking_id}: {ship.description[:40]}",
            shipment_id=ship.id,
            creator_id=created_users[0].id,
            terms=json.dumps({
                "incoterms": random.choice(["CIF", "FOB", "DDP", "EXW"]),
                "governing_law": "English Law",
                "arbitration": "ICC Rules",
                "insurance": True,
                "force_majeure": True,
            }),
            conditions=json.dumps({
                "temperature_range": "2-8°C" if ship.cargo_type == "PHARMA" else "ambient",
                "max_transit_days": 35,
                "require_customs_clearance": True,
                "require_proof_of_delivery": True,
            }),
            penalties=json.dumps({
                "delay_per_day_btc": round(value_btc * 0.001, 8),
                "breach_penalty_btc": round(value_btc * 0.05, 8),
                "max_penalty_btc": round(value_btc * 0.15, 8),
            }),
            total_value_btc=value_btc,
            total_value_usd=ship.value_usd,
            payment_method=random.choice([PaymentMethod.BITCOIN, PaymentMethod.LIGHTNING]),
            escrow_address=generate_taproot_address(f"escrow_{ship.id}"),
            escrow_funded=random.choice([True, False]),
            required_sigs=2,
            current_sigs=2,
            signatures=json.dumps({"sig1": secrets.token_hex(32), "sig2": secrets.token_hex(32)}),
            auto_execute=True,
            status=ContractStatus.EXECUTED if ship.status == ShipmentStatus.DELIVERED else ContractStatus.ACTIVE,
            expiry_date=datetime.utcnow() + timedelta(days=60),
            cross_chain_enabled=False,
        )
        contract.contract_hash = hashlib.sha256(f"{ship.id}{i}".encode()).hexdigest()
        db.add(contract)
        created_contracts.append(contract)

    await db.flush()

    # ── Milestones ────────────────────────────────────────────────────────────
    for i, (contract, ship) in enumerate(zip(created_contracts, created_shipments)):
        template = MILESTONE_TEMPLATES["express"] if ship.priority == "EXPRESS" else MILESTONE_TEMPLATES["standard"]
        for j, m in enumerate(template):
            if j < len(template) - 1:
                if ship.status == ShipmentStatus.DELIVERED:
                    ms_status = MilestoneStatus.COMPLETED
                elif ship.status in [ShipmentStatus.IN_TRANSIT, ShipmentStatus.AT_CUSTOMS]:
                    ms_status = MilestoneStatus.COMPLETED if j < 2 else (
                        MilestoneStatus.IN_PROGRESS if j == 2 else MilestoneStatus.PENDING
                    )
                elif ship.status == ShipmentStatus.DELAYED:
                    ms_status = MilestoneStatus.FAILED if j == 0 else MilestoneStatus.PENDING
                else:
                    ms_status = MilestoneStatus.PENDING
            else:
                ms_status = MilestoneStatus.COMPLETED if ship.status == ShipmentStatus.DELIVERED else MilestoneStatus.PENDING

            ms = Milestone(
                contract_id=contract.id,
                sequence=j,
                title=m["title"],
                payment_pct=m["payment_pct"],
                payment_triggered=ms_status == MilestoneStatus.COMPLETED,
                due_date=datetime.utcnow() + timedelta(days=m["due_days"]),
                completed_at=datetime.utcnow() - timedelta(days=random.randint(1, 5)) if ms_status == MilestoneStatus.COMPLETED else None,
                status=ms_status,
                proof_hash=secrets.token_hex(32) if ms_status == MilestoneStatus.COMPLETED else None,
            )
            db.add(ms)

    await db.flush()

    # ── Contract Parties ──────────────────────────────────────────────────────
    role_cycle = [PartyRole.SUPPLIER, PartyRole.TRANSPORTER, PartyRole.DISTRIBUTOR,
                  PartyRole.CUSTOMS, PartyRole.BUYER]
    for contract in created_contracts:
        for k, role in enumerate(role_cycle[:3]):
            party = ContractParty(
                contract_id=contract.id,
                user_id=created_users[k % len(created_users)].id,
                role=role,
                has_signed=True,
                signature=secrets.token_hex(32),
                signed_at=datetime.utcnow() - timedelta(days=random.randint(1, 10)),
                approved=True,
                payment_share_pct=[50, 35, 15][k],
                btc_address=generate_p2wpkh_address(f"{contract.id}_{k}"),
            )
            db.add(party)

    await db.flush()

    # ── Payments ──────────────────────────────────────────────────────────────
    for contract, ship in zip(created_contracts, created_shipments):
        if ship.status in [ShipmentStatus.IN_TRANSIT, ShipmentStatus.DELIVERED, ShipmentStatus.COMPLETED]:
            num_pmts = random.randint(1, 3)
            for _ in range(num_pmts):
                frac = random.uniform(0.05, 0.30)
                pmt = Payment(
                    contract_id=contract.id,
                    amount_btc=round(contract.total_value_btc * frac, 8),
                    amount_sats=btc_to_sats(contract.total_value_btc * frac),
                    amount_usd=round(contract.total_value_usd * frac, 2),
                    method=contract.payment_method,
                    status=PaymentStatus.CONFIRMED,
                    txid=generate_txid(),
                    recipient_address=generate_p2wpkh_address(secrets.token_hex(8)),
                    confirmations=random.randint(1, 6),
                    block_height=840_000 + random.randint(1, 100),
                    fee_sats=random.randint(200, 800),
                    confirmed_at=datetime.utcnow() - timedelta(hours=random.randint(1, 72)),
                )
                db.add(pmt)

    await db.flush()

    # ── Shipment Events ───────────────────────────────────────────────────────
    for ship in created_shipments:
        events = [
            ("REGISTERED",    "Shipment registered and contract activated.",       "INFO"),
            ("LOCATION_UPDATE", f"Departed {ship.origin} port on schedule.",         "INFO"),
            ("STATUS_CHANGE", "Vessel underway — estimated 18 days to destination.","INFO"),
        ]
        if ship.status == ShipmentStatus.DELAYED:
            events.append(("ALERT", "Weather delay — port closure 24-48h. AI risk updated.", "WARN"))
        if ship.delay_risk_score > 0.6:
            events.append(("AI_ALERT", "AI: High delay risk detected. Mitigation recommended.", "WARN"))

        for et, msg, sev in events:
            ev = ShipmentEvent(
                shipment_id=ship.id,
                event_type=et,
                message=msg,
                severity=sev,
                ai_generated=(et == "AI_ALERT"),
            )
            db.add(ev)

    # ── AI Insights ───────────────────────────────────────────────────────────
    insight_data = [
        ("GLOBAL", None, "DELAY_RISK",   "Typhoon risk: South China Sea corridor",
         "3 vessels on Asia–Europe route face 48-72h weather hold. Reroute advisory issued.", "HIGH", 0.91),
        ("GLOBAL", None, "COST_SAVING",  "Consolidation opportunity detected",
         "2 LCL shipments to Rotterdam share departure window. Merge saves ~$1,240.", "MEDIUM", 0.88),
        ("GLOBAL", None, "DEMAND_FORECAST", "Electronics demand surge Q4",
         "Historical data + PMI signals 22% YoY increase. Book capacity now.", "MEDIUM", 0.76),
    ]
    for et, eid, itype, title, body, impact, conf in insight_data:
        ins = AIInsight(
            entity_type=et, entity_id=eid,
            insight_type=itype, title=title, body=body,
            impact=impact, confidence=conf,
            data=json.dumps({"source": "demo_seed"}),
        )
        db.add(ins)

    await db.commit()
    print(f"[Seed] Done — {len(created_users)} users, {len(created_shipments)} shipments, {len(created_contracts)} contracts.")
    return {
        "users": len(created_users),
        "shipments": len(created_shipments),
        "contracts": len(created_contracts),
    }
