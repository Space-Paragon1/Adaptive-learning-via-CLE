"""per-user experiment assignment and exposure log

Revision ID: 0007_user_level_experiments
Revises: 0006_webcam_quality
Create Date: 2026-12-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0007_user_level_experiments'
down_revision: Union[str, None] = '0006_webcam_quality'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('experiment_assignments', schema=None) as batch_op:
        batch_op.alter_column('session_id', existing_type=sa.String(), nullable=True)
        batch_op.add_column(sa.Column('user_id', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('stratum', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('assigned_at_ms', sa.BigInteger(), nullable=True))
        batch_op.create_foreign_key('fk_assignment_user', 'users', ['user_id'], ['id'])
        batch_op.create_index('ux_assignment_experiment_user', ['experiment_id', 'user_id'], unique=True)

    op.create_table(
        'experiment_exposures',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('experiment_id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=True),
        sa.Column('session_id', sa.String(), nullable=True),
        sa.Column('variant', sa.String(), nullable=False),
        sa.Column('surface', sa.String(), nullable=False),
        sa.Column('ts_ms', sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(['experiment_id'], ['experiments.id']),
        sa.ForeignKeyConstraint(['session_id'], ['sessions.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('experiment_exposures', schema=None) as batch_op:
        batch_op.create_index('ix_exposure_experiment', ['experiment_id', 'variant'], unique=False)
        batch_op.create_index('ix_exposure_user', ['user_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('experiment_exposures', schema=None) as batch_op:
        batch_op.drop_index('ix_exposure_user')
        batch_op.drop_index('ix_exposure_experiment')
    op.drop_table('experiment_exposures')
    with op.batch_alter_table('experiment_assignments', schema=None) as batch_op:
        batch_op.drop_index('ux_assignment_experiment_user')
        batch_op.drop_constraint('fk_assignment_user', type_='foreignkey')
        batch_op.drop_column('assigned_at_ms')
        batch_op.drop_column('stratum')
        batch_op.drop_column('user_id')
        batch_op.alter_column('session_id', existing_type=sa.String(), nullable=False)
