"""logged load predictions with model versions; background training jobs

Revision ID: 0011_model_versions
Revises: 0010_anchor_trials
Create Date: 2026-12-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0011_model_versions'
down_revision: Union[str, None] = '0010_anchor_trials'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'load_predictions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_id', sa.String(), nullable=False),
        sa.Column('ts_ms', sa.BigInteger(), nullable=False),
        sa.Column('context', sa.String(), nullable=False),
        sa.Column('model_version', sa.String(), nullable=False),
        sa.Column('load_score', sa.Float(), nullable=False),
        sa.Column('label', sa.String(), nullable=False),
        sa.Column('shadow_version', sa.String(), nullable=True),
        sa.Column('shadow_score', sa.Float(), nullable=True),
        sa.Column('shadow_label', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['session_id'], ['sessions.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_load_predictions_session_ts', 'load_predictions', ['session_id', 'ts_ms'])
    op.create_index('ix_load_predictions_shadow', 'load_predictions', ['shadow_version'])
    op.create_table(
        'training_jobs',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('requested_by', sa.String(), nullable=True),
        sa.Column('created_at_ms', sa.BigInteger(), nullable=False),
        sa.Column('finished_at_ms', sa.BigInteger(), nullable=True),
        sa.Column('n_samples', sa.Integer(), nullable=True),
        sa.Column('model_version', sa.String(), nullable=True),
        sa.Column('message', sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    op.drop_table('training_jobs')
    op.drop_index('ix_load_predictions_shadow', table_name='load_predictions')
    op.drop_index('ix_load_predictions_session_ts', table_name='load_predictions')
    op.drop_table('load_predictions')
