"""
ChainFlow FastAPI Application — main app factory.
"""
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path

from backend.database import init_db
from backend.routes.auth_routes import router as auth_router
from backend.routes.contract_routes import router as contract_router
from backend.routes.analytics_routes import router as analytics_router
from backend.websocket_manager import manager, simulate_live_updates
from config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    await _seed_demo_data()
    task = asyncio.create_task(simulate_live_updates())
    yield
    # Shutdown
    task.cancel()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Decentralized AI-Assisted Supply Chain Smart Contract Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount routers
app.include_router(auth_router)
app.include_router(contract_router)
app.include_router(analytics_router)

# Serve frontend
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def serve_dashboard():
    index = FRONTEND_DIR / "dashboard.html"
    if index.exists():
        return FileResponse(str(index))
    return {"message": "ChainFlow API running. Visit /docs for API docs."}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket, "global")
    try:
        while True:
            data = await websocket.receive_text()
            # Echo back with ack
            await manager.send_personal(websocket, {"type": "ack", "data": data})
    except WebSocketDisconnect:
        manager.disconnect(websocket, "global")


@app.get("/api/health")
async def health():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "demo_mode": settings.DEMO_MODE,
        "bitcoin_network": settings.BITCOIN_NETWORK,
    }


async def _seed_demo_data():
    """Populate DB with realistic demo data on first run."""
    from backend.database import AsyncSessionLocal
    from backend.models import User, ShipmentContract, ContractStatus, RiskLevel
    from backend.auth import create_user
    from backend.contracts import create_contract
    from sqlalchemy import select
    import json
    from datetime import datetime, timezone, timedelta
    import random

    async with AsyncSessionLocal() as db:
        # Check if already seeded
        result = await db.execute(select(User).limit(1))
        if result.scalar_one_or_none():
            return

        print("🌱 Seeding demo data...")

        # Demo users
        users = []
        demo_accounts = [
            ("alice@chainflow.io", "alice_supplier", "Alice Chen", "Shenzhen Electronics Ltd", "supplier", "CN"),
            ("bob@chainflow.io", "bob_transport", "Bob Müller", "TransOcean Logistics GmbH", "transporter", "DE"),
            ("carol@chainflow.io", "carol_dist", "Carol Smith", "Atlantic Distributors LLC", "distributor", "US"),
            ("dave@chainflow.io", "dave_buyer", "Dave Okafor", "Lagos Consumer Goods", "buyer", "NG"),
            ("eve@chainflow.io", "eve_admin", "Eve Tanaka", "ChainFlow Operations", "admin", "JP"),
        ]
        for email, username, name, company, role, country in demo_accounts:
            u = await create_user(db, email, username, "demo1234!", name, company, role, country)
            users.append(u)
        await db.flush()

        # Demo contracts
        routes = [
            ("Shenzhen Port, China", "Rotterdam Port, Netherlands", 22.54, 114.06, 51.95, 4.48, "sea"),
            ("Singapore Changi Airport", "Los Angeles International Airport", 1.36, 103.99, 33.94, -118.41, "air"),
            ("Dubai Jebel Ali Port", "Felixstowe Port, UK", 24.98, 55.06, 51.96, 1.35, "sea"),
            ("Shanghai Pudong, China", "Hamburg Port, Germany", 31.15, 121.79, 53.54, 9.97, "sea"),
            ("Mumbai JNPT, India", "New York Port, USA", 18.95, 72.95, 40.66, -74.04, "multimodal"),
        ]
        cargo_types = [
            ("Electronics — Consumer Devices", 15000, 280000),
            ("Automotive Parts — EV Components", 42000, 520000),
            ("Pharmaceuticals — Cold Chain", 800, 1200000),
            ("Textile & Apparel", 22000, 85000),
            ("Industrial Machinery", 78000, 950000),
        ]
        statuses_cycle = [
            ContractStatus.ACTIVE, ContractStatus.IN_TRANSIT,
            ContractStatus.PARTIALLY_COMPLETE, ContractStatus.COMPLETE,
            ContractStatus.PENDING_SIGNATURES,
        ]
        milestones_templates = [
            [
                {"title": "Cargo Pickup & Inspection", "payment_pct": 10, "location": "Origin Warehouse"},
                {"title": "Port Departure", "payment_pct": 20, "location": "Origin Port"},
                {"title": "Mid-Journey Checkpoint", "payment_pct": 20, "location": "Waypoint Hub"},
                {"title": "Destination Port Arrival", "payment_pct": 30, "location": "Destination Port"},
                {"title": "Customs Clearance", "payment_pct": 10, "location": "Customs Office"},
                {"title": "Final Delivery", "payment_pct": 10, "location": "Buyer Warehouse"},
            ]
        ]

        for i in range(12):
            idx = i % len(routes)
            cargo_idx = i % len(cargo_types)
            orig, dest, olat, olon, dlat, dlon, mode = routes[idx]
            cargo_desc, weight, value_usd = cargo_types[cargo_idx]
            departure = datetime.now(timezone.utc) - timedelta(days=random.randint(1, 30))
            arrival = departure + timedelta(days=random.randint(14, 45))

            milestones = [
                {**m, "estimated_date": departure + timedelta(days=j * 7)}
                for j, m in enumerate(milestones_templates[0])
            ]
            party_data = [
                {"user_id": users[0].id, "role": "supplier", "payment_share_pct": 0, "approval_required": True},
                {"user_id": users[1].id, "role": "transporter", "payment_share_pct": 70, "approval_required": True},
                {"user_id": users[2].id, "role": "distributor", "payment_share_pct": 30, "approval_required": True},
            ]

            contract = await create_contract(
                db=db, creator_id=users[0].id,
                title=f"CF Contract #{i+1:03d} — {cargo_desc.split('—')[0].strip()}",
                origin=orig, destination=dest,
                transport_mode=mode,
                cargo_description=cargo_desc,
                cargo_weight_kg=float(weight),
                cargo_value_usd=float(value_usd),
                payment_method=random.choice(["lightning", "bitcoin"]),
                estimated_departure=departure,
                estimated_arrival=arrival,
                milestone_data=milestones,
                party_data=party_data,
                origin_lat=olat, origin_lon=olon,
                destination_lat=dlat, destination_lon=dlon,
                incoterms=random.choice(["FOB", "CIF", "DDP", "EXW"]),
            )
            contract.status = statuses_cycle[i % len(statuses_cycle)]
            contract.collected_signatures = random.randint(1, 3)

        await db.commit()
        print(f"✅ Demo data seeded: {len(users)} users, 12 contracts")
