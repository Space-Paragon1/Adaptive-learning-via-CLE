"""event schema version

Revision ID: 0005_event_schema_version
Revises: 0004_consent
Create Date: 2026-12-13
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0005_event_schema_version'
down_revision: Union[str, None] = '0004_consent'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing rows were written before versioning: schema version 1.
    with op.batch_alter_table('events', schema=None) as batch_op:
        batch_op.add_column(sa.Column('schema_version', sa.Integer(), nullable=False, server_default='1'))


def downgrade() -> None:
    with op.batch_alter_table('events', schema=None) as batch_op:
        batch_op.drop_column('schema_version')
