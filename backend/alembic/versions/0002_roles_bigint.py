"""user roles and 64-bit timestamps

Adds users.role (student | researcher | admin) and widens the ts_ms columns
to BIGINT: millisecond epoch timestamps (~1.7e12) overflow a 32-bit INTEGER
on Postgres.

Revision ID: 0002_roles_bigint
Revises: 0001_baseline
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_roles_bigint"
down_revision: Union[str, None] = "0001_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS_TABLES = ("events", "webcam_features", "effort_labels")


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("role", sa.String(), nullable=False, server_default="student"))
    for table in _TS_TABLES:
        with op.batch_alter_table(table) as batch:
            batch.alter_column("ts_ms", existing_type=sa.Integer(), type_=sa.BigInteger(), existing_nullable=False)


def downgrade() -> None:
    for table in _TS_TABLES:
        with op.batch_alter_table(table) as batch:
            batch.alter_column("ts_ms", existing_type=sa.BigInteger(), type_=sa.Integer(), existing_nullable=False)
    with op.batch_alter_table("users") as batch:
        batch.drop_column("role")
