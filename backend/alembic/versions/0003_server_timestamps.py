"""server-side timestamps

Keeps the raw client clock (client_ts_ms) and the server receive time
(received_at_ms) next to ts_ms, which is now in server time. See
app/timestamps.py. Rows from before this migration have NULLs: their ts_ms
is uncorrected client time.

Revision ID: 0003_server_timestamps
Revises: 0002_roles_bigint
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_server_timestamps"
down_revision: Union[str, None] = "0002_roles_bigint"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = ("events", "webcam_features", "effort_labels")


def upgrade() -> None:
    for table in _TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("client_ts_ms", sa.BigInteger(), nullable=True))
            batch.add_column(sa.Column("received_at_ms", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    for table in _TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_column("received_at_ms")
            batch.drop_column("client_ts_ms")
