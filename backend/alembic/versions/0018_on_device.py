"""on-device privacy mode: session flag and federated calibration updates

Revision ID: 0018_on_device
Revises: 0017_lti
Create Date: 2026-12-15
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0018_on_device'
down_revision: Union[str, None] = '0017_lti'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('sessions') as b:
        b.add_column(sa.Column('webcam_on_device', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        'calibration_updates',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('user_id', sa.String(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('model_version', sa.String(), nullable=False),
        sa.Column('d_slope', sa.Float(), nullable=False),
        sa.Column('d_intercept', sa.Float(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('user_id', 'model_version', name='uq_calibration_user_model'),
    )


def downgrade() -> None:
    op.drop_table('calibration_updates')
    with op.batch_alter_table('sessions') as b:
        b.drop_column('webcam_on_device')
