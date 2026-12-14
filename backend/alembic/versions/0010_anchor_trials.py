"""objective anchor trials

Revision ID: 0010_anchor_trials
Revises: 0009_effort_probes
Create Date: 2026-12-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0010_anchor_trials'
down_revision: Union[str, None] = '0009_effort_probes'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'anchor_trials',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('experiment_id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('session_id', sa.String(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('problem_id', sa.String(), nullable=False),
        sa.Column('condition', sa.String(), nullable=False),
        sa.Column('started_at_ms', sa.BigInteger(), nullable=False),
        sa.Column('ended_at_ms', sa.BigInteger(), nullable=True),
        sa.Column('outcome', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['experiment_id'], ['experiments.id']),
        sa.ForeignKeyConstraint(['session_id'], ['sessions.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ux_anchor_position', 'anchor_trials', ['experiment_id', 'user_id', 'position'], unique=True)
    op.create_index('ix_anchor_session', 'anchor_trials', ['session_id'])


def downgrade() -> None:
    op.drop_index('ix_anchor_session', table_name='anchor_trials')
    op.drop_index('ux_anchor_position', table_name='anchor_trials')
    op.drop_table('anchor_trials')
