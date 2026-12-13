"""webcam tracking quality

Revision ID: 0006_webcam_quality
Revises: 0005_event_schema_version
Create Date: 2026-12-13
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0006_webcam_quality'
down_revision: Union[str, None] = '0005_event_schema_version'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('webcam_features', schema=None) as batch_op:
        batch_op.add_column(sa.Column('frames', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('fps', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('calibrated', sa.Boolean(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('webcam_features', schema=None) as batch_op:
        batch_op.drop_column('calibrated')
        batch_op.drop_column('fps')
        batch_op.drop_column('frames')
