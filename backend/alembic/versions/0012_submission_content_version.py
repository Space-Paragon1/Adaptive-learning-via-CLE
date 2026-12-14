"""submissions record hidden-test counts and the content item version

Revision ID: 0012_submission_content_version
Revises: 0011_model_versions
Create Date: 2026-12-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0012_submission_content_version'
down_revision: Union[str, None] = '0011_model_versions'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('submissions') as b:
        b.add_column(sa.Column('hidden_passed', sa.Integer(), nullable=False, server_default='0'))
        b.add_column(sa.Column('hidden_total', sa.Integer(), nullable=False, server_default='0'))
        b.add_column(sa.Column('problem_version', sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('submissions') as b:
        b.drop_column('problem_version')
        b.drop_column('hidden_total')
        b.drop_column('hidden_passed')
