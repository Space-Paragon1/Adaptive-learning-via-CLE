#!/bin/sh
set -e
# Bring the database schema up to date before serving. Hosted deploys run the
# migration once per release instead (fly.toml release_command) and set
# RUN_MIGRATIONS=false, so several machines don't migrate at the same time.
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  alembic upgrade head
fi
exec "$@"
