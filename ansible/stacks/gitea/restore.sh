#!/bin/bash
# Restores Gitea from a dump that dump.sh made (docs/recover.md#gitea): Gitea is stopped, a one-off helper container
# (--volumes-from gitea) replaces the data and repositories from the dump, then Gitea starts and its hooks are regenerated.
set -euo pipefail

DUMPFILE="${1:-}"
if [ ! -f "$DUMPFILE" ]; then
  echo "Usage: $0 /path/to/gitea-dump-<timestamp>.zip" >&2
  exit 1
fi

GITEA_CONTAINER=gitea
echo "Restoring Gitea from: $DUMPFILE"
docker inspect "$GITEA_CONTAINER" >/dev/null || { echo "Error: Gitea container '$GITEA_CONTAINER' not found" >&2; exit 1; }

# The helper uses the image Gitea is already running, so no version is guessed.
GITEA_IMAGE_HELPER="$(docker inspect -f '{{.Config.Image}}' "$GITEA_CONTAINER")"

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
