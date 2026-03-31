"""WebSocket connection manager for real-time updates."""
import asyncio
import json
from datetime import datetime, timezone
from typing import Any
from fastapi import WebSocket


class ConnectionManager:
    def __init__(self):
        self.active: dict[str, list[WebSocket]] = {}  # room_id -> [ws]
        self.global_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket, room: str = "global"):
        await websocket.accept()
        if room == "global":
            self.global_connections.append(websocket)
        else:
            self.active.setdefault(room, []).append(websocket)

    def disconnect(self, websocket: WebSocket, room: str = "global"):
        if room == "global":
            self.active.get("global", [])
            try:
                self.global_connections.remove(websocket)
            except ValueError:
                pass
        else:
            conns = self.active.get(room, [])
            try:
                conns.remove(websocket)
            except ValueError:
                pass

    async def broadcast(self, data: Any, room: str = "global"):
        msg = json.dumps(data, default=str)
        targets = self.global_connections if room == "global" else self.active.get(room, [])
        dead = []
        for ws in targets:
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws, room)

    async def send_personal(self, websocket: WebSocket, data: Any):
        await websocket.send_text(json.dumps(data, default=str))


manager = ConnectionManager()


async def simulate_live_updates():
    """Background task: stream live tracking events and price updates."""
    import random
    statuses = ["on_time", "delayed", "arrived_port", "customs_clearance", "in_transit"]
    routes = [
        ("Shanghai", "Rotterdam", 31.23, 121.47, 51.95, 4.48),
        ("Singapore", "Los Angeles", 1.29, 103.85, 33.74, -118.24),
        ("Dubai", "Felixstowe", 25.26, 55.30, 51.96, 1.35),
    ]
    btc_price = 65_000.0
    while True:
        await asyncio.sleep(3)
        # Price tick
        btc_price += random.uniform(-200, 200)
        await manager.broadcast({
            "type": "price_update",
            "btc_usd": round(btc_price, 2),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        # Random shipment ping
        if random.random() > 0.4:
            orig, dest, orig_lat, orig_lon, dest_lat, dest_lon = random.choice(routes)
            progress = random.random()
            lat = orig_lat + (dest_lat - orig_lat) * progress + random.uniform(-0.5, 0.5)
            lon = orig_lon + (dest_lon - orig_lon) * progress + random.uniform(-0.5, 0.5)
            await manager.broadcast({
                "type": "shipment_update",
                "contract_id": f"demo-{random.randint(1, 10)}",
                "origin": orig, "destination": dest,
                "lat": round(lat, 4), "lon": round(lon, 4),
                "speed_knots": round(random.uniform(8, 25), 1),
                "status": random.choice(statuses),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
