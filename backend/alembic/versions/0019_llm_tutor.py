"""LLM tutor: every request, reply and guardrail outcome

Revision ID: 0019_llm_tutor
Revises: 0018_on_device
Create Date: 2026-12-15
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0019_llm_tutor'
down_revision: Union[str, None] = '0018_on_device'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'tutor_responses',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('session_id', sa.String(), sa.ForeignKey('sessions.id'), nullable=False),
        sa.Column('user_id', sa.String(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('problem_id', sa.String(), nullable=False),
        sa.Column('ts_ms', sa.BigInteger(), nullable=False),
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('level', sa.Integer(), nullable=False),
        sa.Column('load_label', sa.String(), nullable=True),
        sa.Column('mastery', sa.Float(), nullable=False),
        sa.Column('mastery_band', sa.String(), nullable=False),
        sa.Column('question', sa.Text(), nullable=True),
        sa.Column('code', sa.Text(), nullable=False),
        sa.Column('error_output', sa.Text(), nullable=True),
        sa.Column('model', sa.String(), nullable=True),
        sa.Column('request_id', sa.String(), nullable=True),
        sa.Column('stop_reason', sa.String(), nullable=True),
        sa.Column('input_tokens', sa.Integer(), nullable=True),
        sa.Column('output_tokens', sa.Integer(), nullable=True),
        sa.Column('latency_ms', sa.Integer(), nullable=False),
        sa.Column('raw_reply', sa.Text(), nullable=True),
        sa.Column('concept', sa.String(), nullable=True),
        sa.Column('guardrail', sa.String(), nullable=False),
        sa.Column('source', sa.String(), nullable=False),
        sa.Column('shown', sa.Text(), nullable=False),
        sa.Column('helpful', sa.Boolean(), nullable=True),
    )
    op.create_index('ix_tutor_session_problem', 'tutor_responses', ['session_id', 'problem_id'])


def downgrade() -> None:
    op.drop_index('ix_tutor_session_problem', table_name='tutor_responses')
    op.drop_table('tutor_responses')
