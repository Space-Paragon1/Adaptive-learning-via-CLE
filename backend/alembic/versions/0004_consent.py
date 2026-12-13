"""consent records

Revision ID: 0004_consent
Revises: 0003_server_timestamps
Create Date: 2026-12-13 18:08:48.329232
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '0004_consent'
down_revision: Union[str, None] = '0003_server_timestamps'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('consent_records',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('user_id', sa.String(), nullable=False),
    sa.Column('consent_version', sa.String(), nullable=False),
    sa.Column('age_confirmed', sa.Boolean(), nullable=False),
    sa.Column('participate', sa.Boolean(), nullable=False),
    sa.Column('telemetry', sa.Boolean(), nullable=False),
    sa.Column('webcam', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('consent_records', schema=None) as batch_op:
        batch_op.create_index('ix_consent_user', ['user_id', 'id'], unique=False)



def downgrade() -> None:
    with op.batch_alter_table('consent_records', schema=None) as batch_op:
        batch_op.drop_index('ix_consent_user')

    op.drop_table('consent_records')
