#!/bin/bash
# Ansible-managed (roles/encryption). Turns one encrypted folder back into a plain folder, files included:
#   sudo /opt/stacks/scripts/remove-encrypted-folder.sh <folder>
# Run it in a terminal (ssh -t). Stop the containers that use the folder first. If it stops half way, run the same command
# again. The files are copied out of the unlocked folder. The hidden .gocryptfs folder keeps the encrypted copy, for you to
# delete when everything works. See docs/encryption.md#turn-it-off.
set -euo pipefail

here=$(dirname "$(readlink -f "$0")")
containers="$here/after-unlock.d/00-containers.sh"

FOLDER="${1:?Usage: $0 <folder from encrypted_folders>}"
FOLDER="${FOLDER%/}"
# The deploy writes encrypted_folders to this file, one path per line. -x: the whole line; -F: as text, not a pattern.
grep -qxF -- "$FOLDER" "$here/encrypted-folders" || { echo "ERROR: $FOLDER is not in encrypted_folders." >&2; exit 1; }
CIPHER="$(dirname "$FOLDER")/.$(basename "$FOLDER").gocryptfs"   # the hidden folder that holds the encrypted files
PLAIN="$FOLDER.plain"   # the plain copy, until it takes the folder's place

[ -t 0 ] || { echo "ERROR: run this in a terminal (ssh -t <host> sudo ...): it asks for the passphrase." >&2; exit 1; }
[ -d "$CIPHER" ] || { echo "ERROR: $CIPHER does not exist, so there is nothing to decrypt. Is its drive mounted?" >&2; exit 1; }

# A container that has the folder open would keep using it after the files move. Stop it first.
if [ -x "$containers" ]; then
  BUSY=$("$containers" -n "$FOLDER") || true   # no answer from Docker: carry on, the check cannot run without it
  if [ -n "$BUSY" ]; then
    echo "ERROR: stop these containers first (docker stop <name>):" >&2
    echo "$BUSY" >&2
    exit 1
  fi
fi

# 1. Unlock it (unlock.sh asks for the passphrase).
if ! mountpoint -q "$FOLDER/."; then
  "$here/unlock.sh"
fi
mountpoint -q "$FOLDER/." || { echo "ERROR: $FOLDER is not mounted." >&2; exit 1; }

# A backup during the copy would save the files twice. The backup jobs hold the
# same lock (roles/backup/templates/backup-job.service.j2); it ends with this script. Taken after the unlock: gocryptfs
# keeps the descriptors it starts with, so a lock taken before it would be held for as long as the folder is mounted.
exec 9<"$here"
flock -n 9 || { echo "A backup is running. Run this again when it finishes." >&2; exit 1; }

# 2. Copy the files out into $PLAIN, then compare every byte. A full drive would stop the copy half way, and fail Docker and
# the logs on it too, so check for room first. Only on a fresh start: on a rerun part of the copy is already there.
if [ ! -d "$PLAIN" ]; then
  NEED=$(du -sb "$FOLDER" | cut -f1)
  NEED=$((NEED + NEED / 50))
  HAVE=$(df -B1 --output=avail "$FOLDER" | tail -n 1)
  [ "$HAVE" -ge "$NEED" ] || { echo "ERROR: the plain copy needs $NEED bytes free (the folder's size plus 2%), and the drive has $HAVE. Free space first." >&2; exit 1; }
fi
echo "Copying the files out of $FOLDER"
rsync -aHAX --inplace "$FOLDER/" "$PLAIN/"
echo "Comparing the two copies (this reads every file)"
# -c: by content; -n: change nothing, only name what differs.
DIFFERENT=$(rsync -aHcn --out-format=%n "$FOLDER/" "$PLAIN/")
if [ -n "$DIFFERENT" ]; then
  echo "ERROR: these differ between $FOLDER (the originals) and $PLAIN. Nothing is deleted. Run this again. If it names the same files again, check the drive (docs/drive-health.md), delete those files from $PLAIN only, and run it once more." >&2
  echo "$DIFFERENT" >&2
  exit 1
fi

# 3. Lock the folder and put the plain copy in its place.
umount "$FOLDER"
chattr -i "$FOLDER" 2>/dev/null || true
rmdir "$FOLDER"
mv "$PLAIN" "$FOLDER"

echo "$FOLDER is a plain folder again. Next:"
echo "  1. Remove it from encrypted_folders and run: just deploy encryption,backup --limit <host>"
echo "  2. Start the containers that use it."
echo "  3. When everything works, delete the encrypted copy, which backups include until then: sudo rm -r $CIPHER"
