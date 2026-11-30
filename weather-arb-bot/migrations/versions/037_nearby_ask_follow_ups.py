"""nearby_signals.ask_10 / ask_30: the best ask 10 and 30 minutes after the signal.

The Nearby tab showed how the MID moved after a signal; on a wide book that is
mostly the bid catching up, not a price anyone could pay (RESEARCH.md
R-2026-11-30b). The paper test buys at the ask and holds to settlement, so the
ask is what the tab now shows. Read from the same book as mid_10 / mid_30.

Two nullable columns — catalog-only in Postgres. Earlier rows stay NULL.

Revision ID: 037_nearby_ask_follow_ups
Revises: 036_settlement_stations
"""
from alembic import op
import sqlalchemy as sa

revision = "037_nearby_ask_follow_ups"
down_revision = "036_settlement_stations"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("nearby_signals", sa.Column("ask_10", sa.REAL(), nullable=True))
    op.add_column("nearby_signals", sa.Column("ask_30", sa.REAL(), nullable=True))


def downgrade():
    op.drop_column("nearby_signals", "ask_30")
    op.drop_column("nearby_signals", "ask_10")
