"""LTI 1.3: registered platforms, linked identities, one-time login state

Revision ID: 0017_lti
Revises: 0016_consent_share_data
Create Date: 2026-12-15
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0017_lti'
down_revision: Union[str, None] = '0016_consent_share_data'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'lti_platforms',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('issuer', sa.String(), nullable=False),
        sa.Column('client_id', sa.String(), nullable=False),
        sa.Column('deployment_ids', sa.JSON(), nullable=False),
        sa.Column('auth_login_url', sa.String(), nullable=False),
        sa.Column('jwks_url', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('issuer', 'client_id', name='uq_lti_platform'),
    )
    op.create_table(
        'lti_identities',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('platform_id', sa.Integer(), sa.ForeignKey('lti_platforms.id'), nullable=False),
        sa.Column('sub', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('platform_id', 'sub', name='uq_lti_identity'),
    )
    op.create_index('ix_lti_identities_user_id', 'lti_identities', ['user_id'])
    op.create_table(
        'lti_launches',
        sa.Column('state', sa.String(), primary_key=True),
        sa.Column('nonce', sa.String(), nullable=False, unique=True),
        sa.Column('platform_id', sa.Integer(), sa.ForeignKey('lti_platforms.id'), nullable=False),
        sa.Column('expires_ms', sa.BigInteger(), nullable=False),
        sa.Column('used', sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_table('lti_launches')
    op.drop_index('ix_lti_identities_user_id', table_name='lti_identities')
    op.drop_table('lti_identities')
    op.drop_table('lti_platforms')
