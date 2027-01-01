#!/bin/bash
# Garage metadata dump. backup-before.sh runs it with the folder for garage's dumps as $1, keeps the last 3 files there, and
# alerts if this fails. docs/recover.md has the restore.
# The metadata belongs to root, and a copy of a live database can be inconsistent. So Garage writes its own snapshot, and
# docker cp (which needs no shell in the container) copies it out together with the node key and layout.
set -euo pipefail

CONTAINER=garage
META=/var/lib/garage/meta
DUMP="$1/garage-meta-$(date +%Y%m%dT%H%M%S).tar.gz"

umask 077   # the dump holds the node key, so only the backup user may read it
WORK="$(mktemp -d -p /var/tmp)"   # on disk, not /tmp (it can be a small RAM disk), and outside the backed-up dumps folder
trap 'rm -rf "$WORK"' EXIT

docker exec "$CONTAINER" /garage meta snapshot
for name in snapshots node_key node_key.pub cluster_layout; do
  docker cp "$CONTAINER:$META/$name" "$WORK/$name"
done
tar -C "$WORK" -czf "$DUMP.tmp" .
mv "$DUMP.tmp" "$DUMP"   # only a finished dump gets the name that is kept
