#!/bin/bash
# Ansible-managed (roles/encryption). Turns one encrypted folder back into a plain folder, files included:
#   sudo /opt/stacks/scripts/remove-encrypted-folder.sh <folder>
# Run it in a terminal (ssh -t). Stop the containers that use the folder first. If it stops half way, run the same command
# again. The files move out through the unlocked folder, which deletes each encrypted copy: what stays of the .gocryptfs
# folder is its gocryptfs.conf and empty folders, for you to delete. See docs/encryption.md#turn-it-off.
set -euo pipefail

here=$(dirname "$(readlink -f "$0")")
containers="$here/after-unlock.d/00-containers.sh"

FOLDER="${1:?Usage: $0 <folder from encrypted_folders>}"
FOLDER="${FOLDER%/}"
# The deploy writes encrypted_folders to this file, one path per line. -x: the whole line; -F: as text, not a pattern.
grep -qxF -- "$FOLDER" "$here/encrypted-folders" || { echo "ERROR: $FOLDER is not in encrypted_folders." >&2; exit 1; }
CIPHER="$(dirname "$FOLDER")/.$(basename "$FOLDER").gocryptfs"   # the hidden folder that holds the encrypted files
PLAIN="$FOLDER.plain"          # where the files go while they move out
SUMS="$FOLDER.plain.sha256"    # their checksums, taken before the move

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

# A backup during the move could see a file in neither folder and save a snapshot without it. The backup jobs hold the
# same lock (roles/backup/templates/backup-job.service.j2); it ends with this script. Taken after the unlock: gocryptfs
# keeps the descriptors it starts with, so a lock taken before it would be held for as long as the folder is mounted.
exec 9<"$here"
flock -n 9 || { echo "A backup is running. Run this again when it finishes." >&2; exit 1; }

# 2. Move the files out into $PLAIN, then compare checksums. --remove-source-files deletes each source after it copied, but
# late (observed: gigabytes behind the copy), so both copies can exist at once. A full drive stops the move half way, and
# Docker and the logs on that drive fail with it. The free-space check and the checksums run only on a fresh start: on a
# rerun the half-moved folder would count files that are already copied. The same command finishes an interrupted move.
# $PLAIN is made only once the checksums are complete, so it marks a move that started; a sums file without it is retaken.
if [ ! -d "$PLAIN" ]; then
  NEED=$(du -sb "$FOLDER" | cut -f1)
  NEED=$((NEED + NEED / 50))
  HAVE=$(df -B1 --output=avail "$FOLDER" | tail -n 1)
  [ "$HAVE" -ge "$NEED" ] || { echo "ERROR: the plain copy needs $NEED bytes free (the folder's size plus 2%), and the drive has $HAVE. Free space first." >&2; exit 1; }
  echo "Taking checksums of $FOLDER (this reads every file once)"
  (cd "$FOLDER" && find . -type f -exec sha256sum {} + | sort -k2) > "$SUMS"
fi
mkdir -p "$PLAIN"
chown --reference="$FOLDER" "$PLAIN"
chmod --reference="$FOLDER" "$PLAIN"
echo "Moving the files out of $FOLDER"
rsync -aHAX --inplace --remove-source-files "$FOLDER/" "$PLAIN/"
echo "Comparing checksums"
if ! diff "$SUMS" <(cd "$PLAIN" && find . -type f -exec sha256sum {} + | sort -k2) >/dev/null; then
  echo "ERROR: the files in $PLAIN do not match the checksums in $SUMS. Nothing is deleted. Run this again." >&2
  exit 1
fi

# 3. Lock the folder and put the plain files in its place. Only empty folders are left in $FOLDER; anything else stays.
find "$FOLDER" -depth -mindepth 1 -type d -empty -delete
if [ -n "$(ls -A "$FOLDER")" ]; then
  echo "WARNING: $FOLDER still holds files the move did not take. Look at them. Nothing more was done." >&2
  exit 1
fi
umount "$FOLDER"
chattr -i "$FOLDER" 2>/dev/null || true
rmdir "$FOLDER"
mv "$PLAIN" "$FOLDER"
rm -f "$SUMS"

echo "$FOLDER is a plain folder again. Next:"
echo "  1. Remove it from encrypted_folders and run: just deploy encryption,backup --limit <host>"
echo "  2. Start the containers that use it."
echo "  3. When everything works, delete what is left of the encrypted folder (its gocryptfs.conf): sudo rm -r $CIPHER"
