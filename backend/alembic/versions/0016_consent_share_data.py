"""opt-in consent to the open research dataset

Revision ID: 0016_consent_share_data
Revises: 0015_policy_accepted
Create Date: 2026-12-15
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0016_consent_share_data'
down_revision: Union[str, None] = '0015_policy_accepted'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('consent_records') as b:
        b.add_column(sa.Column('share_data', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table('consent_records') as b:
        b.drop_column('share_data')
