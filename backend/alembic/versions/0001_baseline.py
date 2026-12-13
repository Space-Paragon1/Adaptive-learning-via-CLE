"""baseline schema

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-13 12:59:48.144044
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '0001_baseline'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('experiments',
    sa.Column('id', sa.String(), nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('config', sa.JSON(), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('users',
    sa.Column('id', sa.String(), nullable=False),
    sa.Column('email', sa.String(), nullable=False),
    sa.Column('display_name', sa.String(), nullable=False),
    sa.Column('password_hash', sa.String(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('email')
    )
    op.create_table('sessions',
    sa.Column('id', sa.String(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('user_id', sa.String(), nullable=True),
    sa.Column('consent_telemetry', sa.Boolean(), nullable=False),
    sa.Column('consent_webcam', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('effort_labels',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('session_id', sa.String(), nullable=False),
    sa.Column('ts_ms', sa.Integer(), nullable=False),
    sa.Column('rating_1_7', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['session_id'], ['sessions.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_labels_session_ts', 'effort_labels', ['session_id', 'ts_ms'], unique=False)
    op.create_table('events',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('session_id', sa.String(), nullable=False),
    sa.Column('ts_ms', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('payload', sa.JSON(), nullable=False),
    sa.ForeignKeyConstraint(['session_id'], ['sessions.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_events_session_ts', 'events', ['session_id', 'ts_ms'], unique=False)
    op.create_table('experiment_assignments',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('session_id', sa.String(), nullable=False),
    sa.Column('experiment_id', sa.String(), nullable=False),
    sa.Column('variant', sa.String(), nullable=False),
    sa.ForeignKeyConstraint(['experiment_id'], ['experiments.id'], ),
    sa.ForeignKeyConstraint(['session_id'], ['sessions.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_assignment_session', 'experiment_assignments', ['session_id'], unique=False)
    op.create_table('submissions',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('session_id', sa.String(), nullable=False),
    sa.Column('problem_id', sa.String(), nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('correct', sa.Boolean(), nullable=False),
    sa.Column('tests_passed', sa.Integer(), nullable=False),
    sa.Column('tests_total', sa.Integer(), nullable=False),
    sa.Column('submitted_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['session_id'], ['sessions.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_submissions_session', 'submissions', ['session_id'], unique=False)
    op.create_table('webcam_features',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('session_id', sa.String(), nullable=False),
    sa.Column('ts_ms', sa.Integer(), nullable=False),
    sa.Column('face_present', sa.Float(), nullable=False),
    sa.Column('gaze_on_screen', sa.Float(), nullable=False),
    sa.Column('gaze_dispersion', sa.Float(), nullable=False),
    sa.Column('blink_rate', sa.Float(), nullable=False),
    sa.Column('head_motion', sa.Float(), nullable=False),
    sa.Column('away_events', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['session_id'], ['sessions.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_webcam_session_ts', 'webcam_features', ['session_id', 'ts_ms'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_webcam_session_ts', table_name='webcam_features')
    op.drop_table('webcam_features')
    op.drop_index('ix_submissions_session', table_name='submissions')
    op.drop_table('submissions')
    op.drop_index('ix_assignment_session', table_name='experiment_assignments')
    op.drop_table('experiment_assignments')
    op.drop_index('ix_events_session_ts', table_name='events')
    op.drop_table('events')
    op.drop_index('ix_labels_session_ts', table_name='effort_labels')
    op.drop_table('effort_labels')
    op.drop_table('sessions')
    op.drop_table('users')
    op.drop_table('experiments')
