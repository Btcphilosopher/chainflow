"""
ChainFlow — Global Supply Chain Smart Contract Platform
Configuration & Environment Settings
"""
import os
import secrets
from pathlib import Path
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    # ── App ──────────────────────────────────────────────────
    APP_NAME: str = "ChainFlow"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    SECRET_KEY: str = secrets.token_hex(32)

    # ── Database ─────────────────────────────────────────────
    DATABASE_URL: str = f"sqlite+aiosqlite:///{BASE_DIR}/chainflow.db"
    SYNC_DATABASE_URL: str = f"sqlite:///{BASE_DIR}/chainflow.db"

    # ── Bitcoin / Lightning (Demo Mode) ──────────────────────
    BITCOIN_NETWORK: str = "testnet"          # mainnet | testnet | signet | regtest
    BITCOIN_RPC_URL: str = "http://127.0.0.1:18332"
    BITCOIN_RPC_USER: str = "chainflow"
    BITCOIN_RPC_PASS: str = "chainflow_rpc_secret"
    LN_NODE_URL: str = "https://127.0.0.1:8080"
    LN_MACAROON: str = ""                     # base64 admin.macaroon
    LN_TLS_CERT: str = ""                     # path to tls.cert
    DEMO_MODE: bool = True                    # uses simulated blockchain in demo

    # ── AI ────────────────────────────────────────────────────
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    AI_MODEL: str = "claude-sonnet-4-20250514"

    # ── Security ─────────────────────────────────────────────
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24h

    # ── Logistics ────────────────────────────────────────────
    DEFAULT_BTC_CONFIRMATIONS: int = 3
    PAYMENT_TIMEOUT_HOURS: int = 24
    MAX_CONTRACT_PARTIES: int = 10

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
