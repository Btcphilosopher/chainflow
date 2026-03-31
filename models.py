"""
SQLAlchemy ORM models for ChainFlow.
Covers: Users, Contracts, Shipments, Milestones, Payments, Signatures, AuditLog.
"""
import uuid
import json
from datetime import datetime, timezone
from enum import Enum as PyEnum
from typing import Optional

from sqlalchemy import (
    String, Text, Float, Boolean, Integer,
    DateTime, ForeignKey, Enum, JSON,
    Index, UniqueConstraint,
)
from sqlalchemy.orm import relationship, Mapped, mapped_column

from backend.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


# ── Enumerations ─────────────────────────────────────────────────────────────

class UserRole(str, PyEnum):
    ADMIN = "admin"
    SUPPLIER = "supplier"
    TRANSPORTER = "transporter"
    DISTRIBUTOR = "distributor"
    BUYER = "buyer"
    OBSERVER = "observer"


class ContractStatus(str, PyEnum):
    DRAFT = "draft"
    PENDING_SIGNATURES = "pending_signatures"
    ACTIVE = "active"
    IN_TRANSIT = "in_transit"
    PARTIALLY_COMPLETE = "partially_complete"
    COMPLETE = "complete"
    DISPUTED = "disputed"
    CANCELLED = "cancelled"


class MilestoneStatus(str, PyEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETE = "complete"
    SKIPPED = "skipped"


class PaymentStatus(str, PyEnum):
    PENDING = "pending"
    INVOICE_CREATED = "invoice_created"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    REFUNDED = "refunded"


class PaymentMethod(str, PyEnum):
    BITCOIN = "bitcoin"
    LIGHTNING = "lightning"
    STABLECOIN = "stablecoin"
    FIAT_ESCROW = "fiat_escrow"


class RiskLevel(str, PyEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TransportMode(str, PyEnum):
    SEA = "sea"
    AIR = "air"
    RAIL = "rail"
    ROAD = "road"
    MULTIMODAL = "multimodal"
    PIPELINE = "pipeline"


# ── Models ────────────────────────────────────────────────────────────────────

class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[Optional[str]] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.BUYER)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    btc_address: Mapped[Optional[str]] = mapped_column(String(100))   # on-chain settlement
    ln_node_pubkey: Mapped[Optional[str]] = mapped_column(String(200)) # LN pubkey
    public_key: Mapped[Optional[str]] = mapped_column(Text)            # Ed25519 PEM
    country: Mapped[Optional[str]] = mapped_column(String(100))
    timezone_str: Mapped[str] = mapped_column(String(50), default="UTC")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    # relationships
    contracts_as_party: Mapped[list["ContractParty"]] = relationship(back_populates="user")
    signatures: Mapped[list["ContractSignature"]] = relationship(back_populates="signer")
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="user")


class ShipmentContract(Base):
    """Core smart contract entity — represents a full supply chain transaction."""
    __tablename__ = "shipment_contracts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contract_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[ContractStatus] = mapped_column(Enum(ContractStatus), default=ContractStatus.DRAFT, index=True)

    # Parties
    creator_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)

    # Shipment Details
    origin_location: Mapped[str] = mapped_column(String(500), nullable=False)
    origin_lat: Mapped[Optional[float]] = mapped_column(Float)
    origin_lon: Mapped[Optional[float]] = mapped_column(Float)
    destination_location: Mapped[str] = mapped_column(String(500), nullable=False)
    destination_lat: Mapped[Optional[float]] = mapped_column(Float)
    destination_lon: Mapped[Optional[float]] = mapped_column(Float)
    transport_mode: Mapped[TransportMode] = mapped_column(Enum(TransportMode), default=TransportMode.MULTIMODAL)
    cargo_description: Mapped[Optional[str]] = mapped_column(Text)
    cargo_weight_kg: Mapped[Optional[float]] = mapped_column(Float)
    cargo_volume_m3: Mapped[Optional[float]] = mapped_column(Float)
    cargo_value_usd: Mapped[Optional[float]] = mapped_column(Float)
    cargo_hs_code: Mapped[Optional[str]] = mapped_column(String(20))  # Harmonized System code
    incoterms: Mapped[Optional[str]] = mapped_column(String(10))      # FOB, CIF, DDP…

    # Timeline
    estimated_departure: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    estimated_arrival: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    actual_departure: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    actual_arrival: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    # Payment
    total_value_btc: Mapped[Optional[float]] = mapped_column(Float)   # in satoshis
    total_value_usd: Mapped[Optional[float]] = mapped_column(Float)
    payment_method: Mapped[PaymentMethod] = mapped_column(Enum(PaymentMethod), default=PaymentMethod.BITCOIN)
    escrow_address: Mapped[Optional[str]] = mapped_column(String(200)) # multi-sig escrow

    # Blockchain
    contract_hash: Mapped[Optional[str]] = mapped_column(String(64))   # SHA-256 of contract terms
    onchain_tx_id: Mapped[Optional[str]] = mapped_column(String(100))  # funding tx
    block_height: Mapped[Optional[int]] = mapped_column(Integer)
    confirmations: Mapped[int] = mapped_column(Integer, default=0)

    # AI
    risk_level: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel), default=RiskLevel.LOW)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    ai_summary: Mapped[Optional[str]] = mapped_column(Text)
    ai_recommendations: Mapped[Optional[str]] = mapped_column(Text)    # JSON array
    predicted_delay_hours: Mapped[float] = mapped_column(Float, default=0.0)
    optimized_route: Mapped[Optional[str]] = mapped_column(Text)       # JSON

    # Contract Terms (JSON)
    conditions: Mapped[Optional[str]] = mapped_column(Text)  # JSON list of conditions
    penalties: Mapped[Optional[str]] = mapped_column(Text)   # JSON penalty schedule
    special_clauses: Mapped[Optional[str]] = mapped_column(Text)

    # Signatures required
    required_signatures: Mapped[int] = mapped_column(Integer, default=2)
    collected_signatures: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    # Relationships
    parties: Mapped[list["ContractParty"]] = relationship(back_populates="contract", cascade="all, delete-orphan")
    milestones: Mapped[list["Milestone"]] = relationship(back_populates="contract", cascade="all, delete-orphan", order_by="Milestone.sequence")
    payments: Mapped[list["Payment"]] = relationship(back_populates="contract", cascade="all, delete-orphan")
    signatures: Mapped[list["ContractSignature"]] = relationship(back_populates="contract", cascade="all, delete-orphan")
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="contract")
    location_updates: Mapped[list["LocationUpdate"]] = relationship(back_populates="contract", cascade="all, delete-orphan")

    def get_conditions(self) -> list:
        return json.loads(self.conditions) if self.conditions else []

    def get_recommendations(self) -> list:
        return json.loads(self.ai_recommendations) if self.ai_recommendations else []

    def get_optimized_route(self) -> dict:
        return json.loads(self.optimized_route) if self.optimized_route else {}

    @property
    def progress_pct(self) -> float:
        if not self.milestones:
            return 0.0
        completed = sum(1 for m in self.milestones if m.status == MilestoneStatus.COMPLETE)
        return round((completed / len(self.milestones)) * 100, 1)


class ContractParty(Base):
    __tablename__ = "contract_parties"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contract_id: Mapped[str] = mapped_column(ForeignKey("shipment_contracts.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), nullable=False)
    payment_share_pct: Mapped[float] = mapped_column(Float, default=0.0)   # % of total payout
    approval_required: Mapped[bool] = mapped_column(Boolean, default=True)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    contract: Mapped["ShipmentContract"] = relationship(back_populates="parties")
    user: Mapped["User"] = relationship(back_populates="contracts_as_party")

    __table_args__ = (
        UniqueConstraint("contract_id", "user_id", name="uq_contract_party"),
    )


class Milestone(Base):
    """Checkpoints that, when approved, can trigger partial payments."""
    __tablename__ = "milestones"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contract_id: Mapped[str] = mapped_column(ForeignKey("shipment_contracts.id"), nullable=False, index=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[MilestoneStatus] = mapped_column(Enum(MilestoneStatus), default=MilestoneStatus.PENDING, index=True)
    location: Mapped[Optional[str]] = mapped_column(String(500))
    lat: Mapped[Optional[float]] = mapped_column(Float)
    lon: Mapped[Optional[float]] = mapped_column(Float)

    # Conditions to auto-approve
    auto_approve: Mapped[bool] = mapped_column(Boolean, default=False)
    approval_condition: Mapped[Optional[str]] = mapped_column(Text)    # JSON condition spec
    required_approvers: Mapped[int] = mapped_column(Integer, default=1)

    # Payment
    payment_pct: Mapped[float] = mapped_column(Float, default=0.0)     # % of total released here
    payment_amount_btc: Mapped[Optional[float]] = mapped_column(Float) # sats
    payment_triggered: Mapped[bool] = mapped_column(Boolean, default=False)

    # Evidence
    evidence_required: Mapped[bool] = mapped_column(Boolean, default=False)
    evidence_description: Mapped[Optional[str]] = mapped_column(Text)
    evidence_hash: Mapped[Optional[str]] = mapped_column(String(64))   # SHA-256 of doc

    estimated_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    actual_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    delay_hours: Mapped[float] = mapped_column(Float, default=0.0)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    contract: Mapped["ShipmentContract"] = relationship(back_populates="milestones")


class Payment(Base):
    """Individual payment events (on-chain BTC or Lightning invoice)."""
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contract_id: Mapped[str] = mapped_column(ForeignKey("shipment_contracts.id"), nullable=False, index=True)
    milestone_id: Mapped[Optional[str]] = mapped_column(ForeignKey("milestones.id"))
    recipient_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))

    method: Mapped[PaymentMethod] = mapped_column(Enum(PaymentMethod), default=PaymentMethod.LIGHTNING)
    status: Mapped[PaymentStatus] = mapped_column(Enum(PaymentStatus), default=PaymentStatus.PENDING)
    amount_sats: Mapped[int] = mapped_column(Integer, nullable=False)  # satoshis
    amount_usd: Mapped[Optional[float]] = mapped_column(Float)

    # Bitcoin
    btc_address: Mapped[Optional[str]] = mapped_column(String(100))
    tx_id: Mapped[Optional[str]] = mapped_column(String(100))
    confirmations: Mapped[int] = mapped_column(Integer, default=0)

    # Lightning
    ln_invoice: Mapped[Optional[str]] = mapped_column(Text)            # BOLT11 invoice
    ln_payment_hash: Mapped[Optional[str]] = mapped_column(String(64))
    ln_preimage: Mapped[Optional[str]] = mapped_column(String(64))     # proof of payment

    description: Mapped[Optional[str]] = mapped_column(Text)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    contract: Mapped["ShipmentContract"] = relationship(back_populates="payments")


class ContractSignature(Base):
    """Cryptographic signatures from each party on the contract hash."""
    __tablename__ = "contract_signatures"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contract_id: Mapped[str] = mapped_column(ForeignKey("shipment_contracts.id"), nullable=False, index=True)
    signer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    signature_hex: Mapped[str] = mapped_column(Text, nullable=False)   # Ed25519 sig
    public_key_hex: Mapped[str] = mapped_column(Text, nullable=False)
    message_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # what was signed
    signed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)

    contract: Mapped["ShipmentContract"] = relationship(back_populates="signatures")
    signer: Mapped["User"] = relationship(back_populates="signatures")

    __table_args__ = (
        UniqueConstraint("contract_id", "signer_id", name="uq_contract_signature"),
    )


class LocationUpdate(Base):
    """Real-time GPS/AIS/tracking pings for a shipment."""
    __tablename__ = "location_updates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contract_id: Mapped[str] = mapped_column(ForeignKey("shipment_contracts.id"), nullable=False, index=True)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    altitude_m: Mapped[Optional[float]] = mapped_column(Float)
    speed_knots: Mapped[Optional[float]] = mapped_column(Float)
    heading_deg: Mapped[Optional[float]] = mapped_column(Float)
    location_name: Mapped[Optional[str]] = mapped_column(String(500))
    transport_mode: Mapped[Optional[str]] = mapped_column(String(50))
    carrier_name: Mapped[Optional[str]] = mapped_column(String(200))
    tracking_ref: Mapped[Optional[str]] = mapped_column(String(200))
    temperature_c: Mapped[Optional[float]] = mapped_column(Float)      # cold chain
    humidity_pct: Mapped[Optional[float]] = mapped_column(Float)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    contract: Mapped["ShipmentContract"] = relationship(back_populates="location_updates")


class AuditLog(Base):
    """Immutable audit trail for all contract state changes."""
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    contract_id: Mapped[Optional[str]] = mapped_column(ForeignKey("shipment_contracts.id"), index=True)
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    entity_type: Mapped[Optional[str]] = mapped_column(String(100))
    entity_id: Mapped[Optional[str]] = mapped_column(String(36))
    old_value: Mapped[Optional[str]] = mapped_column(Text)
    new_value: Mapped[Optional[str]] = mapped_column(Text)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text)
    ip_address: Mapped[Optional[str]] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    contract: Mapped[Optional["ShipmentContract"]] = relationship(back_populates="audit_logs")
    user: Mapped[Optional["User"]] = relationship(back_populates="audit_logs")
