#!/bin/sh
set -e
# Bring the database schema up to date before serving.
alembic upgrade head
exec "$@"
