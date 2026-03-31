"""
Payment engine — demo Bitcoin/Lightning settlement.
In production: swap demo functions for real LND / Core Lightning gRPC calls.
"""
import asyncio
import random
import secrets
from datetime import datetime, timezone
from typing import Optional

from backend.crypto_utils import (
    generate_demo_btc_address, generate_demo_ln_invoice,
    generate_payment_hash, generate_preimage,
)
from config import settings

BTC_PRICE_USD = 65_000.0   # Demo BTC price; in prod: fetch from CoinGecko/Kraken


async def get_btc_price_usd() -> float:
    """In production, call an exchange API. Demo: return static value."""
    # Simulate slight price fluctuation
    fluctuation = random.uniform(-500, 500)
    return BTC_PRICE_USD + fluctuation


async def usd_to_sats(usd_amount: float) -> int:
    price = await get_btc_price_usd()
    btc = usd_amount / price
    return int(btc * 100_000_000)  # 1 BTC = 1e8 sats


async def sats_to_usd(sats: int) -> float:
    price = await get_btc_price_usd()
    return (sats / 100_000_000) * price


class DemoLightningNode:
    """
    Simulates an LND/CLN node for demo purposes.
    Replace with real gRPC stubs (lnd-grpc / pyln-client) in production.
    """

    def __init__(self):
        self.node_pubkey = secrets.token_hex(33)
        self.alias = "ChainFlow-Demo-Node"
        self.invoices: dict[str, dict] = {}
        self.payments: dict[str, dict] = {}

    async def create_invoice(
        self,
        amount_sats: int,
        description: str = "",
        expiry_seconds: int = 3600,
    ) -> dict:
        payment_hash = generate_payment_hash()
        invoice = generate_demo_ln_invoice(amount_sats, description)
        record = {
            "payment_hash": payment_hash,
            "payment_request": invoice,
            "amount_sats": amount_sats,
            "description": description,
            "expiry": expiry_seconds,
            "status": "open",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.invoices[payment_hash] = record
        return record

    async def pay_invoice(self, bolt11: str) -> dict:
        """Simulate paying a BOLT11 invoice."""
        await asyncio.sleep(random.uniform(0.5, 2.0))  # network latency sim
        preimage = generate_preimage()
        payment_hash = generate_payment_hash()
        success = random.random() > 0.05  # 95% success rate in demo
        result = {
            "payment_hash": payment_hash,
            "payment_preimage": preimage if success else None,
            "status": "SUCCEEDED" if success else "FAILED",
            "fee_msat": random.randint(100, 2000),
            "settled_at": datetime.now(timezone.utc).isoformat() if success else None,
        }
        self.payments[payment_hash] = result
        return result

    async def check_invoice(self, payment_hash: str) -> dict:
        inv = self.invoices.get(payment_hash)
        if not inv:
            return {"status": "not_found"}
        # Simulate settlement after a short random delay
        if inv["status"] == "open" and random.random() > 0.3:
            inv["status"] = "settled"
            inv["settled_at"] = datetime.now(timezone.utc).isoformat()
            inv["payment_preimage"] = generate_preimage()
        return inv

    async def get_node_info(self) -> dict:
        return {
            "pubkey": self.node_pubkey,
            "alias": self.alias,
            "num_active_channels": random.randint(10, 50),
            "num_peers": random.randint(5, 20),
            "block_height": random.randint(800_000, 810_000),
            "synced_to_chain": True,
        }


class DemoBitcoinNode:
    """
    Simulates Bitcoin RPC calls.
    Replace with python-bitcoinrpc or requests to bitcoind in production.
    """

    def __init__(self):
        self.mempool: dict[str, dict] = {}
        self.block_height = 830_000

    async def get_new_address(self) -> str:
        return generate_demo_btc_address(settings.BITCOIN_NETWORK)

    async def create_multisig(self, m: int, pubkeys: list[str]) -> dict:
        address = generate_demo_btc_address(settings.BITCOIN_NETWORK)
        redeem_script = secrets.token_hex(100)
        return {
            "address": address,
            "redeem_script": redeem_script,
            "descriptor": f"wsh(multi({m},{','.join(pubkeys)}))",
        }

    async def send_to_address(self, address: str, amount_btc: float) -> str:
        """Returns txid."""
        await asyncio.sleep(random.uniform(0.1, 0.5))
        return secrets.token_hex(32)

    async def get_transaction(self, txid: str) -> dict:
        conf = random.randint(0, 10)
        return {
            "txid": txid,
            "confirmations": conf,
            "blockheight": self.block_height - conf,
            "amount": random.uniform(0.001, 1.0),
            "fee": random.uniform(0.00001, 0.0001),
            "time": datetime.now(timezone.utc).isoformat(),
        }

    async def get_mempool_info(self) -> dict:
        return {
            "size": random.randint(100, 5000),
            "bytes": random.randint(100_000, 5_000_000),
            "fee_rate_sat_vb": random.uniform(5, 50),
        }

    async def get_blockchain_info(self) -> dict:
        return {
            "chain": settings.BITCOIN_NETWORK,
            "blocks": self.block_height,
            "headers": self.block_height,
            "difficulty": 84381461788831.34,
            "mediantime": int(datetime.now(timezone.utc).timestamp()),
        }


# Singleton instances
ln_node = DemoLightningNode()
btc_node = DemoBitcoinNode()


async def create_payment_invoice(
    amount_sats: int,
    description: str,
    method: str = "lightning",
) -> dict:
    """Unified payment creation endpoint."""
    if method == "lightning":
        return await ln_node.create_invoice(amount_sats, description)
    else:
        address = await btc_node.get_new_address()
        return {
            "address": address,
            "amount_sats": amount_sats,
            "amount_btc": amount_sats / 1e8,
            "status": "pending",
        }


async def settle_milestone_payment(
    contract_id: str,
    milestone_id: str,
    amount_sats: int,
    recipient_address: str,
    method: str = "lightning",
) -> dict:
    """Trigger automatic payment when a milestone is approved."""
    description = f"ChainFlow milestone payment | contract:{contract_id} | milestone:{milestone_id}"
    if method == "lightning":
        invoice = await ln_node.create_invoice(amount_sats, description)
        # In production: auto-pay from escrow wallet
        payment = await ln_node.pay_invoice(invoice["payment_request"])
        return {
            "method": "lightning",
            "invoice": invoice["payment_request"],
            "payment_hash": invoice["payment_hash"],
            "preimage": payment.get("payment_preimage"),
            "status": payment["status"],
            "fee_msat": payment.get("fee_msat", 0),
        }
    else:
        amount_btc = amount_sats / 1e8
        txid = await btc_node.send_to_address(recipient_address, amount_btc)
        return {
            "method": "bitcoin",
            "txid": txid,
            "address": recipient_address,
            "amount_btc": amount_btc,
            "amount_sats": amount_sats,
            "status": "broadcast",
        }
