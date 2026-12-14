"""study flow steps (pre-test, learning, post-test, SUS, retention)

Revision ID: 0008_study_steps
Revises: 0007_user_level_experiments
Create Date: 2026-12-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0008_study_steps'
down_revision: Union[str, None] = '0007_user_level_experiments'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'study_steps',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('experiment_id', sa.String(), nullable=False),
        sa.Column('step', sa.String(), nullable=False),
        sa.Column('form', sa.String(), nullable=True),
        sa.Column('answers', sa.JSON(), nullable=True),
        sa.Column('score', sa.Float(), nullable=True),
        sa.Column('max_score', sa.Float(), nullable=True),
        sa.Column('ts_ms', sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(['experiment_id'], ['experiments.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ux_study_step', 'study_steps', ['experiment_id', 'user_id', 'step'], unique=True)
    op.create_index('ix_study_step_user', 'study_steps', ['user_id'])


def downgrade() -> None:
    op.drop_index('ix_study_step_user', table_name='study_steps')
    op.drop_index('ux_study_step', table_name='study_steps')
    op.drop_table('study_steps')
