#!/usr/bin/env bash
# Run the tutor for a pilot on one laptop (docs/study/PILOT_ON_A_LAPTOP.md).
#
#   deploy/pilot/pilot.sh setup                 make .env with fresh random passwords (once)
#   deploy/pilot/pilot.sh up                    build and start; the app is at http://localhost:3000
#   deploy/pilot/pilot.sh admin <email>         give a registered account the admin role
#   deploy/pilot/pilot.sh study <name>          start the two-arm study (docs/study/configs/two_arm.json)
#   deploy/pilot/pilot.sh experiments           list experiments with their ids
#   deploy/pilot/pilot.sh stop-study <id>       stop an experiment
#   deploy/pilot/pilot.sh export <id>           de-identified participants CSV into pilot-data/
#   deploy/pilot/pilot.sh backup                full database dump into pilot-data/
#   deploy/pilot/pilot.sh cli <args...>         any `python -m app.cli` command
#   deploy/pilot/pilot.sh status | logs | down
#   deploy/pilot/pilot.sh destroy               delete the pilot's database and all its data
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
DC=(docker compose -p tutor-pilot -f docker-compose.yml -f docker-compose.pilot.yml)
OUT="$ROOT/pilot-data"

die() { echo "error: $*" >&2; exit 1; }
need_env() { [ -f .env ] || die "no .env yet: run '$0 setup' first"; }
cli() { need_env; "${DC[@]}" exec -T backend python -m app.cli "$@"; }
private_dir() { mkdir -p "$OUT"; chmod 700 "$OUT"; }

cmd="${1:-help}"
[ $# -gt 0 ] && shift

case "$cmd" in
  setup)
    if [ -f .env ] && grep -q '^PILOT_SECRET_KEY=' .env; then
      echo ".env already has pilot secrets; keeping them (changing them would lock you out of the database)."
      exit 0
    fi
    command -v openssl >/dev/null || die "openssl is needed to make random passwords"
    umask 077
    {
      echo "# Pilot secrets, made by deploy/pilot/pilot.sh setup. Keep this file private; never commit it."
      echo "PILOT_DB_PASSWORD=$(openssl rand -hex 24)"
      echo "PILOT_RUNNER_TOKEN=$(openssl rand -hex 32)"
      echo "PILOT_SECRET_KEY=$(openssl rand -hex 32)"
    } >> .env
    echo "wrote .env with new random passwords"
    ;;
  up)
    need_env
    "${DC[@]}" up -d --build
    echo "starting; open http://localhost:3000 in a minute ('$0 status' shows progress)"
    ;;
  admin)
    [ $# -eq 1 ] || die "usage: $0 admin <email>"
    cli set-role "$1" admin
    ;;
  study)
    [ $# -eq 1 ] || die "usage: $0 study <name>, e.g. pilot-2027-01"
    need_env
    "${DC[@]}" exec -T backend python -m app.cli experiment-create --name "$1" --config - \
      < docs/study/configs/two_arm.json
    ;;
  experiments)
    cli experiments
    ;;
  stop-study)
    [ $# -eq 1 ] || die "usage: $0 stop-study <id>"
    cli experiment-active "$1" off
    ;;
  export)
    [ $# -eq 1 ] || die "usage: $0 export <experiment id>"
    private_dir
    file="$OUT/participants-$1.csv"
    (umask 077; cli export-participants "$1" --out - > "$file")
    echo "wrote $file"
    ;;
  backup)
    need_env
    private_dir
    file="$OUT/backup-$(date +%Y%m%d-%H%M%S).sql.gz"
    (umask 077; "${DC[@]}" exec -T db pg_dump -U alt_user adaptive_load | gzip > "$file")
    echo "wrote $file (it contains personal data: keep it on an encrypted disk)"
    ;;
  cli)
    cli "$@"
    ;;
  status)
    "${DC[@]}" ps
    ;;
  logs)
    "${DC[@]}" logs --tail 100 "$@"
    ;;
  down)
    "${DC[@]}" down
    echo "stopped; the data is kept for next time"
    ;;
  destroy)
    read -r -p "Delete the pilot database and ALL its data for good? Type 'delete': " answer
    [ "$answer" = "delete" ] || die "not deleted"
    "${DC[@]}" down -v
    echo "deleted the pilot's containers and data volumes (pilot-data/ is left for you to handle)"
    ;;
  help|-h|--help)
    sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'
    ;;
  *)
    die "unknown command '$cmd' (try '$0 help')"
    ;;
esac
