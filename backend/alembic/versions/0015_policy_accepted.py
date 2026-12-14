"""whether the learner took each suggested instructional move

Revision ID: 0015_policy_accepted
Revises: 0014_learner_model_policy
Create Date: 2026-12-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0015_policy_accepted'
down_revision: Union[str, None] = '0014_learner_model_policy'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('policy_decisions') as b:
        b.add_column(sa.Column('accepted', sa.Boolean(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('policy_decisions') as b:
        b.drop_column('accepted')
