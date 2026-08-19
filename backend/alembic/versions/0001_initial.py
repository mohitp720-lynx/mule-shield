"""Initial migration — creates Account, Transaction, Alert, Case tables.

Revision ID: 0001_initial
Revises: 
Create Date: 2024-01-01 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Enums ────────────────────────────────────────────────────────────────
    risk_status_enum = sa.Enum("clean", "watch", "flagged", name="risk_status_enum")
    channel_enum = sa.Enum("SWIFT", "ACH", "WIRE", "INTERNAL", "CRYPTO", name="channel_enum")
    typology_enum = sa.Enum(
        "fan_out", "fan_in", "cycle", "gather_scatter",
        "smurfing", "layering", "mule_chain", "unknown",
        name="typology_enum",
    )
    alert_status_enum = sa.Enum("open", "reviewed", "dismissed", name="alert_status_enum")

    risk_status_enum.create(op.get_bind(), checkfirst=True)
    channel_enum.create(op.get_bind(), checkfirst=True)
    typology_enum.create(op.get_bind(), checkfirst=True)
    alert_status_enum.create(op.get_bind(), checkfirst=True)

    # ── accounts ─────────────────────────────────────────────────────────────
    op.create_table(
        "accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("account_age_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("avg_txn_amount", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("txn_frequency", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("in_degree", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("out_degree", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_new_account", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("current_risk_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("risk_status", risk_status_enum, nullable=False, server_default="clean"),
    )
    op.create_index("ix_accounts_id", "accounts", ["id"])

    # ── transactions ─────────────────────────────────────────────────────────
    op.create_table(
        "transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("sender_account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("receiver_account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("channel", channel_enum, nullable=False, server_default="ACH"),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.create_index("ix_transactions_id", "transactions", ["id"])
    op.create_index("ix_transactions_sender_account_id", "transactions", ["sender_account_id"])
    op.create_index("ix_transactions_receiver_account_id", "transactions", ["receiver_account_id"])
    op.create_index("ix_transactions_timestamp", "transactions", ["timestamp"])

    # ── alerts ───────────────────────────────────────────────────────────────
    op.create_table(
        "alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("triggered_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("typology", typology_enum, nullable=False, server_default="unknown"),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("status", alert_status_enum, nullable=False, server_default="open"),
    )
    op.create_index("ix_alerts_id", "alerts", ["id"])
    op.create_index("ix_alerts_account_id", "alerts", ["account_id"])
    op.create_index("ix_alerts_triggered_at", "alerts", ["triggered_at"])

    # ── cases ────────────────────────────────────────────────────────────────
    op.create_table(
        "cases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("alert_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("alerts.id"), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("subgraph_snapshot", postgresql.JSONB(), nullable=True),
        sa.Column("explanation", postgresql.JSONB(), nullable=True),
    )
    op.create_index("ix_cases_id", "cases", ["id"])
    op.create_index("ix_cases_alert_id", "cases", ["alert_id"])


def downgrade() -> None:
    op.drop_table("cases")
    op.drop_table("alerts")
    op.drop_table("transactions")
    op.drop_table("accounts")
    for enum_name in ("risk_status_enum", "channel_enum", "typology_enum", "alert_status_enum"):
        sa.Enum(name=enum_name).drop(op.get_bind(), checkfirst=True)
