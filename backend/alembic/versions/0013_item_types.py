"""item presentations (worked, faded, Parsons...) and the item type of each submission

Revision ID: 0013_item_types
Revises: 0012_submission_content_version
Create Date: 2026-12-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0013_item_types'
down_revision: Union[str, None] = '0012_submission_content_version'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'item_presentations',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_id', sa.String(), nullable=False),
        sa.Column('problem_id', sa.String(), nullable=False),
        sa.Column('problem_version', sa.Integer(), nullable=True),
        sa.Column('item_type', sa.String(), nullable=False),
        sa.Column('level', sa.Integer(), nullable=True),
        sa.Column('source', sa.String(), nullable=False),
        sa.Column('ts_ms', sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(['session_id'], ['sessions.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_item_presentations_session', 'item_presentations', ['session_id', 'ts_ms'])
    with op.batch_alter_table('submissions') as b:
        b.add_column(sa.Column('item_type', sa.String(), nullable=False, server_default='full'))


def downgrade() -> None:
    with op.batch_alter_table('submissions') as b:
        b.drop_column('item_type')
    op.drop_index('ix_item_presentations_session', table_name='item_presentations')
    op.drop_table('item_presentations')
