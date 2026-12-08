#!/bin/bash
set -euo pipefail

# Restore Immich DB or Gitea from dump files
# Usage: ./restore-services.sh immich /path/to/immich-db-*.sql.gz
#        ./restore-services.sh gitea /path/to/gitea-dump-*.zip
#
# Immich: immich_server is stopped, the dump is replayed in one transaction, then it starts again.
# Gitea: the container is stopped, a one-off helper container (--volumes-from gitea)
# replaces the data and repositories from the dump, then Gitea starts and its hooks are regenerated.

if [ $# -lt 2 ]; then
  echo "Usage: $0 <immich|gitea> <dump-file>"
  exit 1
fi

TARGET="$1"
DUMPFILE="$2"

if [ ! -f "$DUMPFILE" ]; then
  echo "Error: Dump file not found: $DUMPFILE" >&2
  exit 1
fi

case "$TARGET" in
  immich)
    IMMICH_SERVER_CONTAINER="${IMMICH_SERVER_CONTAINER:-immich_server}"
    IMMICH_DB_CONTAINER="${IMMICH_DB_CONTAINER:-immich_postgres}"
    # Must match POSTGRES_USER in ansible/stacks/immich/compose.yml.j2 (and its dump.sh).
    IMMICH_DB_USER="${IMMICH_DB_USER:-immich}"

    echo "Restoring Immich DB from: $DUMPFILE"
    # Immich must not write while the database is replaced. On failure it is left stopped, as Gitea is below.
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
    ;;

  gitea)
    GITEA_CONTAINER="${GITEA_CONTAINER:-gitea}"
    echo "Restoring Gitea from: $DUMPFILE"
    docker inspect "$GITEA_CONTAINER" >/dev/null || { echo "Error: Gitea container '$GITEA_CONTAINER' not found" >&2; exit 1; }

    # The helper uses the image Gitea is already running, so no version is guessed.
    GITEA_IMAGE_HELPER="${GITEA_IMAGE_HELPER:-$(docker inspect -f '{{.Config.Image}}' "$GITEA_CONTAINER")}"

    echo "Stopping Gitea to ensure consistency..."
    docker stop "$GITEA_CONTAINER" >/dev/null
    # If the restore fails below, Gitea stays stopped on purpose: starting it on half-restored data is worse.
    trap 'echo "Restore FAILED. Gitea is left stopped; fix the error above and rerun." >&2' ERR

    echo "Running helper container to wipe and restore files into Gitea volumes..."
    # The helper's script comes on standard input (a quoted heredoc), so nothing in it needs escaping.
    docker run --rm -i \
      --name gitea-restore-helper \
      --volumes-from "$GITEA_CONTAINER" \
      -v "$(readlink -f "$DUMPFILE")":/tmp/dump.zip:ro \
      "$GITEA_IMAGE_HELPER" bash -s <<'HELPER'
set -euo pipefail
unzip -o /tmp/dump.zip -d /tmp/restore
cd /tmp/restore
# The zip's data/gitea.db is a raw copy taken while Gitea ran; gitea-db.sql is the consistent export, so the database
# is rebuilt from it (Gitea's documented restore). Built before anything is wiped, so a bad dump stops here.
sqlite3 /tmp/restore/gitea.db.new < gitea-db.sql
rm -rf /data/gitea/* /data/git/repositories/*
if [ -d data ]; then
  mkdir -p /data/gitea
  cp -a data/. /data/gitea/
fi
# The dump keeps app.ini at its top level; the wipe above removed the one in /data/gitea/conf.
mkdir -p /data/gitea/conf
cp app.ini /data/gitea/conf/app.ini
rm -f /data/gitea/gitea.db-wal /data/gitea/gitea.db-shm
mv /tmp/restore/gitea.db.new /data/gitea/gitea.db
if [ -d repos ]; then
  mkdir -p /data/git/repositories
  cp -a repos/. /data/git/repositories/
fi
chown -R git:git /data
HELPER

    echo "Starting Gitea..."
    docker start "$GITEA_CONTAINER" >/dev/null
    trap - ERR   # Gitea runs from here on; a failure below is reported as it is
    # The repositories' hooks hold paths of the host the dump came from. Gitea refuses to run as root, hence --user git.
    docker exec --user git "$GITEA_CONTAINER" gitea --config /data/gitea/conf/app.ini admin regenerate hooks
    echo "Gitea restore complete."
    ;;

  *)
    echo "Unknown target: $TARGET. This script restores immich and gitea; Garage is restored by hand (docs/recover.md#garage)." >&2
    exit 1
    ;;
esac
