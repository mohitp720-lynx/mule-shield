"""
db/models.py
------------
SQLAlchemy 2.x ORM models for Mule Shield.

Tables
------
- Account     : tracked bank accounts with aggregated risk features
- Transaction : individual money transfer events
- Alert       : GNN-triggered risk escalations
- Case        : investigated alert with subgraph + explanation snapshot
"""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean, Column, DateTime, Enum, Float, ForeignKey,
    Integer, String, Text, JSON, func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    """Shared declarative base for all ORM models."""
    pass


# ── Account ────────────────────────────────────────────────────────────────────

class Account(Base):
    """
    Represents a bank account node in the transaction graph.

    risk_status values: 'clean' | 'watch' | 'flagged'
    """
    __tablename__ = "accounts"

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Graph-derived features (updated incrementally by the inference engine)
    account_age_days = Column(Integer, nullable=False, default=0)
    avg_txn_amount   = Column(Float, nullable=False, default=0.0)
    txn_frequency    = Column(Float, nullable=False, default=0.0)   # txns/day
    in_degree        = Column(Integer, nullable=False, default=0)
    out_degree       = Column(Integer, nullable=False, default=0)
    is_new_account   = Column(Boolean, nullable=False, default=True)

    # GNN output
    current_risk_score = Column(Float, nullable=False, default=0.0)
    risk_status = Column(
        Enum("clean", "watch", "flagged", name="risk_status_enum"),
        nullable=False,
        default="clean",
    )

    # Relationships
    sent_transactions     = relationship("Transaction", foreign_keys="Transaction.sender_account_id",   back_populates="sender")
    received_transactions = relationship("Transaction", foreign_keys="Transaction.receiver_account_id", back_populates="receiver")
    alerts = relationship("Alert", back_populates="account")

    def __repr__(self) -> str:
        return f"<Account id={self.id} risk={self.risk_status} score={self.current_risk_score:.3f}>"


# ── Transaction ───────────────────────────────────────────────────────────────

class Transaction(Base):
    """
    Directed money transfer edge between two accounts.

    channel values: 'SWIFT' | 'ACH' | 'WIRE' | 'INTERNAL' | 'CRYPTO'
    is_synthetic: True for injected demo typology transactions
    """
    __tablename__ = "transactions"

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )
    sender_account_id   = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True)
    receiver_account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True)

    amount       = Column(Float, nullable=False)
    currency     = Column(String(3), nullable=False, default="USD")
    timestamp    = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    channel      = Column(
        Enum("SWIFT", "ACH", "WIRE", "INTERNAL", "CRYPTO", name="channel_enum"),
        nullable=False,
        default="ACH",
    )
    is_synthetic = Column(Boolean, nullable=False, default=False)

    # Relationships
    sender   = relationship("Account", foreign_keys=[sender_account_id],   back_populates="sent_transactions")
    receiver = relationship("Account", foreign_keys=[receiver_account_id], back_populates="received_transactions")

    def __repr__(self) -> str:
        return f"<Transaction id={self.id} amount={self.amount:.2f} {self.currency}>"


# ── Alert ─────────────────────────────────────────────────────────────────────

class Alert(Base):
    """
    GNN-triggered risk escalation for a single account.

    typology values: 'fan_out' | 'fan_in' | 'cycle' | 'gather_scatter' |
                     'smurfing' | 'layering' | 'mule_chain' | 'unknown'
    status values:   'open' | 'reviewed' | 'dismissed'
    """
    __tablename__ = "alerts"

    id         = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True)

    triggered_at      = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    typology          = Column(
        Enum(
            "fan_out", "fan_in", "cycle", "gather_scatter",
            "smurfing", "layering", "mule_chain", "unknown",
            name="typology_enum",
        ),
        nullable=False,
        default="unknown",
    )
    confidence_score  = Column(Float, nullable=False, default=0.0)
    status            = Column(
        Enum("open", "reviewed", "dismissed", name="alert_status_enum"),
        nullable=False,
        default="open",
    )

    # Relationships
    account = relationship("Account", back_populates="alerts")
    case    = relationship("Case",    back_populates="alert", uselist=False)

    def __repr__(self) -> str:
        return f"<Alert id={self.id} typology={self.typology} status={self.status}>"


# ── Case ──────────────────────────────────────────────────────────────────────

class Case(Base):
    """
    Investigation record for a confirmed alert.

    subgraph_snapshot: JSON — nodes/edges of the local neighbourhood
    explanation:       JSON — top-N contributing neighbours/edges + GNN weights
    """
    __tablename__ = "cases"

    id         = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    alert_id   = Column(UUID(as_uuid=True), ForeignKey("alerts.id"), nullable=False, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    subgraph_snapshot = Column(JSON, nullable=True)   # {nodes: [...], edges: [...]}
    explanation       = Column(JSON, nullable=True)   # {top_neighbors: [...], weights: [...]}

    # Relationships
    alert = relationship("Alert", back_populates="case")

    def __repr__(self) -> str:
        return f"<Case id={self.id} alert_id={self.alert_id}>"
