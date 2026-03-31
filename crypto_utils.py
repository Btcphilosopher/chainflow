"""
Cryptographic utilities: Ed25519 key generation, signing, verification,
contract hashing, and Bitcoin address generation (demo mode).
"""
import hashlib
import secrets
import base64
import json
from datetime import datetime, timezone
from typing import Optional

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey, Ed25519PublicKey
)
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature


def generate_keypair() -> tuple[str, str]:
    """Return (private_key_hex, public_key_hex) as hex strings."""
    private_key = Ed25519PrivateKey.generate()
    private_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_key = private_key.public_key()
    public_bytes = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return private_bytes.hex(), public_bytes.hex()


def sign_message(message: str, private_key_hex: str) -> str:
    """Sign a UTF-8 message with an Ed25519 private key. Returns signature hex."""
    private_bytes = bytes.fromhex(private_key_hex)
    private_key = Ed25519PrivateKey.from_private_bytes(private_bytes)
    sig = private_key.sign(message.encode("utf-8"))
    return sig.hex()


def verify_signature(message: str, signature_hex: str, public_key_hex: str) -> bool:
    """Verify an Ed25519 signature. Returns True if valid."""
    try:
        public_bytes = bytes.fromhex(public_key_hex)
        public_key = Ed25519PublicKey.from_public_bytes(public_bytes)
        public_key.verify(
            bytes.fromhex(signature_hex),
            message.encode("utf-8"),
        )
        return True
    except (InvalidSignature, ValueError):
        return False


def hash_contract(contract_data: dict) -> str:
    """Deterministic SHA-256 hash of a contract's immutable fields."""
    canonical = json.dumps(contract_data, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def hash_document(content: bytes) -> str:
    """SHA-256 of arbitrary bytes (evidence documents)."""
    return hashlib.sha256(content).hexdigest()


# ── Bitcoin Demo Addresses ────────────────────────────────────────────────────

_B58_ALPHABET = b"123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _b58encode(data: bytes) -> str:
    count = 0
    for byte in data:
        if byte == 0:
            count += 1
        else:
            break
    n = int.from_bytes(data, "big")
    result = b""
    while n > 0:
        n, r = divmod(n, 58)
        result = bytes([_B58_ALPHABET[r]]) + result
    return ("1" * count + result.decode("ascii"))


def generate_demo_btc_address(network: str = "testnet") -> str:
    """Generate a plausible-looking P2PKH address for demo/testnet."""
    random_bytes = secrets.token_bytes(20)
    version = b"\x6f" if network == "testnet" else b"\x00"
    payload = version + random_bytes
    checksum = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    return _b58encode(payload + checksum)


def generate_demo_ln_invoice(amount_sats: int, description: str = "") -> str:
    """Generate a fake BOLT11-style invoice string for demo mode."""
    rand = secrets.token_hex(16)
    prefix = "lntb" if True else "lnbc"  # testnet
    return f"{prefix}{amount_sats}n1pj{rand}xq{secrets.token_hex(32)}"


def generate_payment_hash() -> str:
    return secrets.token_hex(32)


def generate_preimage() -> str:
    return secrets.token_hex(32)


def derive_multisig_address(pubkeys: list[str], m: int = 2) -> str:
    """Generate a pseudo-multisig address from multiple pubkeys (demo)."""
    combined = "".join(sorted(pubkeys)) + str(m)
    h = hashlib.sha256(combined.encode()).digest()
    # P2SH prefix = 0xc4 testnet
    payload = b"\xc4" + h[:20]
    checksum = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    return _b58encode(payload + checksum)
