#!/bin/bash
# Immich database dump. backup-before.sh runs it with the dump folder as $1, keeps the last 3 files named immich-*, and
# alerts if this fails. restore-stacks.sh and docs/recover.md depend on the file name immich-db-*.sql.gz.
set -euo pipefail

CONTAINER=immich_postgres
DB_USER=immich   # POSTGRES_USER in compose.yml, also in restore-stacks.sh
DUMP="$1/immich-db-$(date +%Y%m%dT%H%M%S).sql.gz"

docker exec "$CONTAINER" true   # a stopped container fails here, not after the wait below
# Just after an unlock Postgres may still be starting: wait up to 2 minutes.
for _ in $(seq 60); do
  docker exec "$CONTAINER" pg_isready --quiet --username="$DB_USER" && break
  sleep 2
done

# Only the `immich` database (POSTGRES_DB in compose.yml). pg_dumpall would also drop and recreate the role and the
# maintenance database, which the restore cannot do while connected as that role.
docker exec "$CONTAINER" pg_dump --clean --if-exists --username="$DB_USER" immich | gzip > "$DUMP.tmp"
mv "$DUMP.tmp" "$DUMP"   # only a finished dump gets the name that is kept
