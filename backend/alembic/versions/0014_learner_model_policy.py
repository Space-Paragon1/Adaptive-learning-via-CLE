"""per-skill mastery (Elo) and logged policy decisions with propensities

Revision ID: 0014_learner_model_policy
Revises: 0013_item_types
Create Date: 2026-12-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0014_learner_model_policy'
down_revision: Union[str, None] = '0013_item_types'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'skill_mastery',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('skill', sa.String(), nullable=False),
        sa.Column('theta', sa.Float(), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('updated_ms', sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'skill', name='uq_skill_mastery_user_skill'),
    )
    op.create_table(
        'policy_decisions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=True),
        sa.Column('problem_id', sa.String(), nullable=False),
        sa.Column('skill', sa.String(), nullable=False),
        sa.Column('ts_ms', sa.BigInteger(), nullable=False),
        sa.Column('trigger', sa.String(), nullable=False),
        sa.Column('load_label', sa.String(), nullable=True),
        sa.Column('mastery', sa.Float(), nullable=False),
        sa.Column('context', sa.String(), nullable=False),
        sa.Column('policy', sa.String(), nullable=False),
        sa.Column('candidates', sa.JSON(), nullable=False),
        sa.Column('action', sa.String(), nullable=False),
        sa.Column('propensity', sa.Float(), nullable=False),
        sa.Column('reward', sa.Integer(), nullable=True),
        sa.Column('rewarded_ms', sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(['session_id'], ['sessions.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_policy_decisions_session', 'policy_decisions', ['session_id', 'reward'])
    op.create_index('ix_policy_decisions_context', 'policy_decisions', ['context', 'action'])


def downgrade() -> None:
    op.drop_index('ix_policy_decisions_context', table_name='policy_decisions')
    op.drop_index('ix_policy_decisions_session', table_name='policy_decisions')
    op.drop_table('policy_decisions')
    op.drop_table('skill_mastery')
