#!/bin/bash
# Restores Immich's database from a dump that dump.sh made (docs/recover.md#immich): immich_server is stopped, the dump is
# replayed in one transaction, then it starts again.
set -euo pipefail

DUMPFILE="${1:-}"
if [ ! -f "$DUMPFILE" ]; then
  echo "Usage: $0 /path/to/immich-db-<timestamp>.sql.gz" >&2
  exit 1
fi

IMMICH_SERVER_CONTAINER=immich_server
IMMICH_DB_CONTAINER=immich_postgres
# POSTGRES_USER in compose.yml, also in dump.sh.
IMMICH_DB_USER=immich

echo "Restoring Immich DB from: $DUMPFILE"
# Immich must not write while the database is replaced. If the restore fails, it stays stopped: starting it on half-restored data is worse.
docker stop "$IMMICH_SERVER_CONTAINER" >/dev/null
trap 'echo "Restore FAILED. Immich is left stopped; fix the error above and rerun." >&2' ERR
docker start "$IMMICH_DB_CONTAINER" >/dev/null
timeout 120 bash -c "until docker exec $IMMICH_DB_CONTAINER pg_isready -q; do sleep 1; done" \
  || { echo "Postgres ($IMMICH_DB_CONTAINER) did not start within 2 minutes." >&2; exit 1; }
# --single-transaction: a replay that stops half way changes nothing.
gunzip -c "$DUMPFILE" | docker exec -i "$IMMICH_DB_CONTAINER" \
  psql -v ON_ERROR_STOP=1 --single-transaction --username="$IMMICH_DB_USER" immich
docker start "$IMMICH_SERVER_CONTAINER" >/dev/null
echo "Immich DB restored"
