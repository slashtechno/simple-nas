#!/bin/bash
# Gitea dump. backup-before.sh runs it with the dump folder as $1, keeps the last 3 files named gitea-*, and alerts if
# this fails. restore-stacks.sh and docs/recover.md depend on the file name gitea-dump-*.zip.
set -euo pipefail

CONTAINER=gitea
NAME="gitea-dump-$(date +%Y%m%dT%H%M%S).zip"

# The dump is made inside the container; it is removed there however this script ends, so failed runs do not pile up.
trap 'docker exec "$CONTAINER" rm -f "/tmp/$NAME" || true' EXIT
docker exec --user git "$CONTAINER" gitea dump \
  --config /data/gitea/conf/app.ini --tempdir /tmp --file "/tmp/$NAME" --skip-log
docker cp "$CONTAINER:/tmp/$NAME" "$1/$NAME.tmp"
mv "$1/$NAME.tmp" "$1/$NAME"   # only a finished dump gets the name that is kept
