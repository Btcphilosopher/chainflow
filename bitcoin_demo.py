"""
ChainFlow — Bitcoin & Lightning Network Integration (Demo Mode)
Simulates Bitcoin on-chain txs and Lightning Network payments.
Swap in real LND / CLN / BTCPay calls for production.
"""

import hashlib
import hmac
import os
import random
import secrets
import time
import json
import asyncio
from datetime import datetime
from typing import Optional
from dataclasses import dataclass, asdict, field


# ── BTC Helpers ───────────────────────────────────────────────────────────────

SATS_PER_BTC = 100_000_000

def btc_to_sats(btc: float) -> int:
    return int(btc * SATS_PER_BTC)

def sats_to_btc(sats: int) -> float:
    return sats / SATS_PER_BTC

def usd_to_btc(usd: float, btc_price: float = 65000.0) -> float:
    return usd / btc_price

def btc_to_usd(btc: float, btc_price: float = 65000.0) -> float:
    return btc * btc_price


# ── Address Generation ─────────────────────────────────────────────────────────

def generate_p2wpkh_address(seed: Optional[str] = None) -> str:
    """Generate a realistic-looking native SegWit address (demo)."""
    raw = (seed or secrets.token_hex(20)).encode()
    h = hashlib.sha256(raw).hexdigest()[:38]
    return f"bc1q{h}"

def generate_taproot_address(seed: Optional[str] = None) -> str:
    """Generate a realistic-looking Taproot address (demo)."""
    raw = (seed or secrets.token_hex(32)).encode()
    h = hashlib.sha256(raw).hexdigest()[:58]
    return f"bc1p{h}"

def generate_ln_node_id() -> str:
    """Generate a realistic Lightning node ID (compressed pubkey hex)."""
    prefix = random.choice(["02", "03"])
    body = secrets.token_hex(32)
    return f"{prefix}{body}"

def generate_ln_invoice(amount_sats: int, memo: str = "", expiry: int = 3600) -> str:
    """Generate a mock BOLT11 Lightning invoice."""
    raw = f"{amount_sats}{memo}{secrets.token_hex(16)}"
    h = hashlib.sha256(raw.encode()).hexdigest()
    return f"lnbc{amount_sats}u1p{h[:58]}xzy0{h[58:72]}"

def generate_txid() -> str:
    """Generate a realistic-looking Bitcoin transaction ID."""
    return secrets.token_hex(32)

def generate_block_hash() -> str:
    """Generate a mock block hash."""
    return "000000000000" + secrets.token_hex(26)

def generate_contract_escrow_address(contract_id: str, parties: list[str]) -> str:
    """Derive a deterministic P2WSH multisig address for a contract (demo)."""
    payload = ":".join(sorted(parties)) + contract_id
    h = hashlib.sha256(payload.encode()).hexdigest()[:38]
    return f"bc1q{h}"


# ── Data Classes ──────────────────────────────────────────────────────────────

@dataclass
class BTCTransaction:
    txid: str
    amount_sats: int
    amount_btc: float
    from_address: str
    to_address: str
    fee_sats: int
    status: str            # PENDING / BROADCASTING / CONFIRMED / FAILED
    confirmations: int = 0
    block_height: Optional[int] = None
    block_hash: Optional[str] = None
    broadcast_at: Optional[str] = None
    confirmed_at: Optional[str] = None
    memo: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class LNPayment:
    payment_hash: str
    payment_request: str
    amount_sats: int
    amount_btc: float
    destination_node: str
    status: str            # PENDING / IN_FLIGHT / SETTLED / FAILED
    fee_sats: int = 0
    preimage: Optional[str] = None
    route_hops: int = 0
    settled_at: Optional[str] = None
    memo: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class NetworkStats:
    btc_price_usd: float
    mempool_size: int
    avg_fee_sat_vbyte: float
    block_height: int
    ln_network_capacity_btc: float
    ln_channels: int
    ln_nodes: int
    timestamp: str


# ── Bitcoin Node Client (Demo) ─────────────────────────────────────────────────

class BitcoinNodeDemo:
    """
    Simulates a full Bitcoin node with realistic-ish RPC behaviour.
    Replace with actual bitcoin-rpc / bitcoinlib calls for production.
    """

    def __init__(self):
        self._base_block_height = 840_000
        self._fee_rates = {"economy": 3, "standard": 8, "express": 18}
        self._btc_price = 65_432.10
        self._mempool: dict[str, BTCTransaction] = {}
        self._blocks: list[dict] = []
        self._confirmations_per_tx: dict[str, int] = {}

    async def get_network_stats(self) -> NetworkStats:
        await asyncio.sleep(0.05)
        # Simulate price drift
        self._btc_price *= random.uniform(0.9998, 1.0002)
        return NetworkStats(
            btc_price_usd=round(self._btc_price, 2),
            mempool_size=random.randint(8_000, 25_000),
            avg_fee_sat_vbyte=random.uniform(4, 22),
            block_height=self._base_block_height + random.randint(0, 5),
            ln_network_capacity_btc=5_821.44,
            ln_channels=72_193,
            ln_nodes=16_477,
            timestamp=datetime.utcnow().isoformat(),
        )

    async def broadcast_transaction(
        self,
        from_address: str,
        to_address: str,
        amount_btc: float,
        fee_rate: str = "standard",
        memo: str = "",
    ) -> BTCTransaction:
        await asyncio.sleep(0.1)

        sats     = btc_to_sats(amount_btc)
        fee_rate_val = self._fee_rates.get(fee_rate, 8)
        fee_sats = fee_rate_val * random.randint(140, 250)  # typical tx vbytes

        tx = BTCTransaction(
            txid=generate_txid(),
            amount_sats=sats,
            amount_btc=amount_btc,
            from_address=from_address,
            to_address=to_address,
            fee_sats=fee_sats,
            status="BROADCASTING",
            broadcast_at=datetime.utcnow().isoformat(),
            memo=memo,
        )
        self._mempool[tx.txid] = tx
        self._confirmations_per_tx[tx.txid] = 0
        return tx

    async def get_transaction(self, txid: str) -> Optional[BTCTransaction]:
        await asyncio.sleep(0.05)
        tx = self._mempool.get(txid)
        if not tx:
            return None
        # Simulate confirmations accumulating
        confs = self._confirmations_per_tx.get(txid, 0)
        if confs < 6 and random.random() < 0.3:
            confs += 1
            self._confirmations_per_tx[txid] = confs
        tx.confirmations = confs
        if confs >= 1 and tx.status == "BROADCASTING":
            tx.status = "CONFIRMED"
            tx.block_height = self._base_block_height + 1
            tx.block_hash = generate_block_hash()
            tx.confirmed_at = datetime.utcnow().isoformat()
        return tx

    async def get_address_balance(self, address: str) -> dict:
        await asyncio.sleep(0.05)
        # Demo: return plausible values
        bal_sats = random.randint(0, 5_000_000)
        return {
            "address": address,
            "balance_sats": bal_sats,
            "balance_btc": sats_to_btc(bal_sats),
            "balance_usd": btc_to_usd(sats_to_btc(bal_sats), self._btc_price),
            "unconfirmed_sats": random.randint(0, 100_000),
        }


# ── Lightning Network Client (Demo) ───────────────────────────────────────────

class LightningNodeDemo:
    """
    Simulates an LND / CLN node with BOLT11 invoice handling.
    Replace with lnd-grpc / cln-rpc / btcpay SDK for production.
    """

    def __init__(self):
        self.node_id    = generate_ln_node_id()
        self.alias      = "chainflow-ln-0"
        self._payments: dict[str, LNPayment] = {}
        self._invoices: dict[str, dict]      = {}

    async def get_node_info(self) -> dict:
        await asyncio.sleep(0.05)
        return {
            "node_id": self.node_id,
            "alias": self.alias,
            "color": "#f7931a",
            "active_channels": random.randint(8, 32),
            "pending_channels": random.randint(0, 3),
            "peers": random.randint(12, 50),
            "local_balance_sats": random.randint(500_000, 5_000_000),
            "remote_balance_sats": random.randint(500_000, 5_000_000),
            "is_synced_to_chain": True,
            "block_height": 840_001,
        }

    async def create_invoice(
        self,
        amount_sats: int,
        memo: str = "",
        expiry: int = 3600,
    ) -> dict:
        await asyncio.sleep(0.05)
        payment_hash = secrets.token_hex(32)
        invoice = generate_ln_invoice(amount_sats, memo, expiry)
        data = {
            "payment_hash": payment_hash,
            "payment_request": invoice,
            "amount_sats": amount_sats,
            "amount_btc": sats_to_btc(amount_sats),
            "memo": memo,
            "expiry": expiry,
            "status": "OPEN",
            "created_at": datetime.utcnow().isoformat(),
        }
        self._invoices[payment_hash] = data
        return data

    async def pay_invoice(
        self,
        payment_request: str,
        amount_sats: Optional[int] = None,
    ) -> LNPayment:
        await asyncio.sleep(random.uniform(0.3, 1.5))  # simulate route-finding

        payment_hash = secrets.token_hex(32)
        preimage     = secrets.token_hex(32)
        sats         = amount_sats or random.randint(1_000, 100_000)
        fee_sats     = max(1, int(sats * 0.001))  # 0.1% routing fee

        result = random.random()
        if result < 0.92:   # 92% success rate
            status = "SETTLED"
            settled_at = datetime.utcnow().isoformat()
        else:
            status = "FAILED"
            settled_at = None
            preimage = None

        pmt = LNPayment(
            payment_hash=payment_hash,
            payment_request=payment_request,
            amount_sats=sats,
            amount_btc=sats_to_btc(sats),
            destination_node=generate_ln_node_id(),
            status=status,
            fee_sats=fee_sats,
            preimage=preimage,
            route_hops=random.randint(1, 4),
            settled_at=settled_at,
            memo="ChainFlow contract payment",
        )
        self._payments[payment_hash] = pmt
        return pmt

    async def send_keysend(
        self,
        dest_node_id: str,
        amount_sats: int,
        memo: str = "",
    ) -> LNPayment:
        """Keysend (spontaneous) payment — no invoice required."""
        await asyncio.sleep(random.uniform(0.2, 0.8))

        payment_hash = secrets.token_hex(32)
        success = random.random() < 0.90

        pmt = LNPayment(
            payment_hash=payment_hash,
            payment_request="",  # keysend has no invoice
            amount_sats=amount_sats,
            amount_btc=sats_to_btc(amount_sats),
            destination_node=dest_node_id,
            status="SETTLED" if success else "FAILED",
            fee_sats=max(1, int(amount_sats * 0.0005)),
            preimage=secrets.token_hex(32) if success else None,
            route_hops=random.randint(1, 3),
            settled_at=datetime.utcnow().isoformat() if success else None,
            memo=memo,
        )
        self._payments[payment_hash] = pmt
        return pmt

    async def list_payments(self, limit: int = 20) -> list[dict]:
        await asyncio.sleep(0.05)
        pmts = list(self._payments.values())
        return [p.to_dict() for p in pmts[-limit:]]


# ── Escrow Engine ─────────────────────────────────────────────────────────────

class EscrowEngine:
    """
    Manages multi-party contract escrows on-chain.
    In production, this would coordinate with a 2-of-3 multisig or
    a DLC (Discreet Log Contract) oracle setup.
    """

    def __init__(self, btc_node: BitcoinNodeDemo, ln_node: LightningNodeDemo):
        self.btc = btc_node
        self.ln  = ln_node
        self._escrows: dict[str, dict] = {}

    async def create_escrow(
        self,
        contract_id: str,
        party_addresses: list[str],
        amount_btc: float,
        payment_method: str = "BITCOIN",
    ) -> dict:
        escrow_address = generate_contract_escrow_address(contract_id, party_addresses)
        escrow = {
            "contract_id": contract_id,
            "address": escrow_address,
            "amount_btc": amount_btc,
            "amount_sats": btc_to_sats(amount_btc),
            "payment_method": payment_method,
            "funded": False,
            "released": False,
            "parties": party_addresses,
            "created_at": datetime.utcnow().isoformat(),
        }
        self._escrows[contract_id] = escrow
        return escrow

    async def fund_escrow(
        self, contract_id: str, funder_address: str
    ) -> BTCTransaction:
        escrow = self._escrows.get(contract_id)
        if not escrow:
            raise ValueError(f"Escrow {contract_id} not found")

        tx = await self.btc.broadcast_transaction(
            from_address=funder_address,
            to_address=escrow["address"],
            amount_btc=escrow["amount_btc"],
            fee_rate="standard",
            memo=f"ChainFlow escrow funding: {contract_id[:8]}",
        )
        escrow["funded"] = True
        escrow["funding_txid"] = tx.txid
        return tx

    async def release_payment(
        self,
        contract_id: str,
        recipient_address: str,
        amount_btc: float,
        milestone_title: str = "",
        use_lightning: bool = False,
    ) -> dict:
        escrow = self._escrows.get(contract_id)
        if not escrow:
            raise ValueError(f"Escrow {contract_id} not found")
        if not escrow["funded"]:
            raise ValueError("Escrow not yet funded")

        if use_lightning:
            sats = btc_to_sats(amount_btc)
            invoice = await self.ln.create_invoice(
                amount_sats=sats,
                memo=f"Milestone: {milestone_title}",
            )
            pmt = await self.ln.pay_invoice(invoice["payment_request"], sats)
            return {
                "method": "LIGHTNING",
                "payment": pmt.to_dict(),
                "milestone": milestone_title,
            }
        else:
            tx = await self.btc.broadcast_transaction(
                from_address=escrow["address"],
                to_address=recipient_address,
                amount_btc=amount_btc,
                fee_rate="express",
                memo=f"Milestone: {milestone_title}",
            )
            return {
                "method": "BITCOIN",
                "transaction": tx.to_dict(),
                "milestone": milestone_title,
            }

    async def refund_escrow(
        self, contract_id: str, refund_address: str
    ) -> BTCTransaction:
        escrow = self._escrows.get(contract_id)
        if not escrow:
            raise ValueError(f"No escrow for {contract_id}")
        tx = await self.btc.broadcast_transaction(
            from_address=escrow["address"],
            to_address=refund_address,
            amount_btc=escrow["amount_btc"],
            fee_rate="standard",
            memo=f"Escrow refund: {contract_id[:8]}",
        )
        escrow["released"] = True
        return tx


# ── Singleton instances ────────────────────────────────────────────────────────
btc_node = BitcoinNodeDemo()
ln_node  = LightningNodeDemo()
escrow_engine = EscrowEngine(btc_node, ln_node)
