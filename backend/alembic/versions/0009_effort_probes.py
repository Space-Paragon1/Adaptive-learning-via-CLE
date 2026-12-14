"""experience sampling: Paas effort probes

Revision ID: 0009_effort_probes
Revises: 0008_study_steps
Create Date: 2026-12-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0009_effort_probes'
down_revision: Union[str, None] = '0008_study_steps'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'effort_probes',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_id', sa.String(), nullable=False),
        sa.Column('ts_ms', sa.BigInteger(), nullable=False),
        sa.Column('client_ts_ms', sa.BigInteger(), nullable=True),
        sa.Column('received_at_ms', sa.BigInteger(), nullable=True),
        sa.Column('rating_1_9', sa.Integer(), nullable=True),
        sa.Column('trigger', sa.String(), nullable=False),
        sa.Column('window_ms', sa.Integer(), nullable=False),
        sa.Column('problem_id', sa.String(), nullable=True),
        sa.Column('response_ms', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['session_id'], ['sessions.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_probes_session_ts', 'effort_probes', ['session_id', 'ts_ms'])


def downgrade() -> None:
    op.drop_index('ix_probes_session_ts', table_name='effort_probes')
    op.drop_table('effort_probes')
