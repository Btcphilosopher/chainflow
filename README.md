# ⬡ CHAINFLOW — Decentralized Supply Chain Smart Contracts

**AI-Assisted · Bitcoin · Lightning Network · Ed25519 Signatures**

A full-stack Python logistics platform where global shipments are represented as
executable smart contracts, settled in Bitcoin/Lightning, and tracked via a
hypermodern web dashboard.

---

## Architecture

```
chainflow/
├── main.py                    ← Entry point (uvicorn server)
├── config.py                  ← Settings & environment
├── requirements.txt
├── .env.example
│
├── backend/
│   ├── app.py                 ← FastAPI app factory + lifespan + seeding
│   ├── database.py            ← Async SQLAlchemy engine
│   ├── models.py              ← ORM models (8 tables)
│   ├── auth.py                ← JWT auth + user management
│   ├── contracts.py           ← Smart contract engine (lifecycle)
│   ├── payments.py            ← Bitcoin + Lightning settlement engine
│   ├── ai_engine.py           ← Claude AI: risk, routes, forecasting
│   ├── crypto_utils.py        ← Ed25519, SHA-256, BTC address gen
│   ├── websocket_manager.py   ← Real-time push updates
│   └── routes/
│       ├── auth_routes.py     ← /api/auth/*
│       ├── contract_routes.py ← /api/contracts/*
│       └── analytics_routes.py← /api/analytics/*
│
├── frontend/
│   └── dashboard.html         ← Hypermodern single-page dashboard
│
└── scripts/
    └── demo_client.py         ← Rich CLI demo walkthrough
```

---

## Quick Start

### 1. Install dependencies

```bash
cd chainflow
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env — at minimum set ANTHROPIC_API_KEY
# DEMO_MODE=true works without any Bitcoin/Lightning node
```

### 3. Run the server

```bash
python main.py
# OR with auto-reload:
uvicorn backend.app:app --reload --port 8000
```

### 4. Open the dashboard

```
http://localhost:8000          ← Live dashboard
http://localhost:8000/docs     ← Interactive API docs (Swagger UI)
```

### 5. Run the CLI demo

```bash
python scripts/demo_client.py run-demo
python scripts/demo_client.py list-contracts
python scripts/demo_client.py show-contract <contract_id>
```

---

## Demo Credentials

The server auto-seeds 5 users and 12 contracts on first run:

| Role         | Email                     | Password    |
|--------------|---------------------------|-------------|
| Supplier     | alice@chainflow.io        | demo1234!   |
| Transporter  | bob@chainflow.io          | demo1234!   |
| Distributor  | carol@chainflow.io        | demo1234!   |
| Buyer        | dave@chainflow.io         | demo1234!   |
| Admin        | eve@chainflow.io          | demo1234!   |

---

## API Reference

### Authentication
```
POST /api/auth/register    Register new user → returns Ed25519 keypair
POST /api/auth/token       Login → JWT token
GET  /api/auth/me          Current user info
```

### Smart Contracts
```
POST   /api/contracts                          Create contract
GET    /api/contracts                          List contracts (filter by status)
GET    /api/contracts/{id}                     Get contract detail
POST   /api/contracts/{id}/sign                Add Ed25519 signature
PATCH  /api/contracts/{id}/milestones/{mid}    Update milestone status
POST   /api/contracts/{id}/location            Add GPS tracking update
GET    /api/contracts/{id}/ai-recommendations  Get AI recommendations
```

### AI Engine
```
POST /api/contracts/ai/risk-analysis    Claude risk assessment
POST /api/contracts/ai/optimize-route   Route optimization
GET  /api/contracts/blockchain/status   LN + BTC node status
```

### Analytics
```
GET /api/analytics/dashboard          KPI summary
GET /api/analytics/shipment-volume    Daily volume chart data
GET /api/analytics/payment-flow       Payment settlement data
GET /api/analytics/route-performance  Top routes by efficiency
GET /api/analytics/risk-heatmap       Risk distribution
GET /api/analytics/transport-modes    Modal split data
```

### WebSocket
```
ws://localhost:8000/ws    ← Subscribe to real-time updates
```

Messages published:
- `{"type": "price_update", "btc_usd": 65432.10}`
- `{"type": "shipment_update", "contract_id": "...", "lat": 31.2, "lon": 121.5, ...}`

---

## Smart Contract Lifecycle

```
DRAFT → PENDING_SIGNATURES → ACTIVE → IN_TRANSIT
                                          ↓
                              PARTIALLY_COMPLETE
                                          ↓
                                      COMPLETE
                                  (or DISPUTED)
```

### Milestone Payment Triggers

Each milestone has a `payment_pct` (0-100). When a milestone is marked
`COMPLETE`, the contract engine:

1. Calculates `payment_amount = total_contract_value * payment_pct / 100`
2. Creates a `Payment` record
3. Calls `settle_milestone_payment()` → Lightning invoice or on-chain BTC
4. Updates `payment_triggered = True`

### Multi-Party Signatures

Contracts require N-of-M Ed25519 signatures before activation:
- Each party calls `POST /api/contracts/{id}/sign` with their signature
- When `collected_signatures >= required_signatures`, the contract activates
- A multi-sig escrow address is derived from all collected public keys

---

## Production Deployment

### Switch to PostgreSQL
```env
DATABASE_URL=postgresql+asyncpg://user:pass@host/chainflow
```

### Connect Real Lightning Node (LND)
```env
DEMO_MODE=false
LN_NODE_URL=https://your-lnd-host:8080
LN_MACAROON=<base64-admin-macaroon>
LN_TLS_CERT=/path/to/tls.cert
```
Replace `DemoLightningNode` in `backend/payments.py` with `lnd-grpc` stubs.

### Connect Bitcoin Core
```env
BITCOIN_RPC_URL=http://127.0.0.1:8332
BITCOIN_RPC_USER=your_user
BITCOIN_RPC_PASS=your_password
```
Replace `DemoBitcoinNode` with `python-bitcoinrpc` calls.

### Run with Gunicorn + nginx
```bash
gunicorn backend.app:app -w 4 -k uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000
```

---

## Tech Stack

| Layer      | Technology                                              |
|------------|--------------------------------------------------------|
| Backend    | Python 3.11 · FastAPI · Async SQLAlchemy · Pydantic    |
| Database   | SQLite (dev) · PostgreSQL (prod) · aiosqlite           |
| Auth       | JWT (python-jose) · bcrypt · Ed25519 (cryptography)    |
| AI         | Anthropic Claude Sonnet (risk, routes, forecasting)    |
| Payments   | Bitcoin + Lightning Network (demo) / LND gRPC (prod)   |
| Frontend   | Vanilla JS · Chart.js · WebSocket · CSS Grid           |
| Realtime   | FastAPI WebSocket · asyncio background tasks           |
| CLI        | Click · Rich                                           |

---

## License

MIT — Built for educational and demonstration purposes.
Bitcoin/Lightning integrations are in demo/testnet mode by default.
