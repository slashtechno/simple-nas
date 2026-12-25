#!/bin/bash
# Ansible-managed (roles/encryption). Encrypts one folder from encrypted_folders, existing data included:
#   sudo /opt/stacks/scripts/setup-encrypted-folder.sh <folder>
# Run it in a terminal (ssh -t). Stop the containers that use the folder first. If it stops half way (a lost connection),
# run the same command again: every step checks what is already done. Then see docs/encryption.md#set-up-a-folder.
set -euo pipefail

here=$(dirname "$(readlink -f "$0")")
containers="$here/after-unlock.d/00-containers.sh"

FOLDER="${1:?Usage: $0 <folder from encrypted_folders>}"
FOLDER="${FOLDER%/}"
# The deploy writes encrypted_folders to this file, one path per line. -x: the whole line; -F: as text, not a pattern.
grep -qxF -- "$FOLDER" "$here/encrypted-folders" || { echo "ERROR: $FOLDER is not in encrypted_folders. Add it there and deploy encryption first." >&2; exit 1; }
CIPHER="$(dirname "$FOLDER")/.$(basename "$FOLDER").gocryptfs"   # the hidden folder that holds the encrypted files
PLAIN="$FOLDER.plain"          # where the existing files wait while they move in
SUMS="$FOLDER.plain.sha256"    # their checksums, taken before the move

# A folder that does not exist usually means its drive is not mounted: creating it here would put the files on the root drive.
[ -d "$FOLDER" ] || { echo "ERROR: $FOLDER does not exist. Is its drive mounted? (A new folder: create it first with mkdir.)" >&2; exit 1; }
# A run that stopped before gocryptfs.conf was written starts this step again.
[ -e "$CIPHER/gocryptfs.conf" ] && NEW=0 || NEW=1

[ -t 0 ] || { echo "ERROR: run this in a terminal (ssh -t <host> sudo ...): it asks for the passphrase and shows the master key." >&2; exit 1; }

# A container that has the folder open keeps the old files. Stop it first: it would see the folder empty after the mount.
if [ -x "$containers" ]; then
  BUSY=$("$containers" -n "$FOLDER") || true   # no answer from Docker: carry on, the check cannot run without it
  if [ -n "$BUSY" ]; then
    echo "ERROR: stop these containers first (docker stop <name>):" >&2
    echo "$BUSY" >&2
    # The unlock below would start these before their files are back in the folder.
    [ ! -s "$here/.stopped-for-lock" ] || echo "Those marked 'stopped by the lock' are stopped already: delete $here/.stopped-for-lock, run this again, and start them yourself at the end." >&2
    exit 1
  fi
fi

# Asked once and used for every step, so it is never typed twice. A new folder asks twice, to catch a typing mistake.
IFS= read -rsp "gocryptfs passphrase: " PASS; echo
[ -n "$PASS" ] || { echo "ERROR: no passphrase given." >&2; exit 1; }
if [ "$NEW" = 1 ]; then
  IFS= read -rsp "Again: " AGAIN; echo
  [ "$PASS" = "$AGAIN" ] || { echo "ERROR: the two passphrases differ." >&2; exit 1; }
fi

# 1. Create the encrypted files. Existing files move aside (a rename, so it is instant) and the folder takes their owner.
if [ "$NEW" = 1 ]; then
  if [ -n "$(ls -A "$FOLDER")" ]; then
    [ ! -e "$PLAIN" ] || { echo "ERROR: $FOLDER and $PLAIN both exist. Move one away." >&2; exit 1; }
    # rsync deletes a finished source file late (observed: gigabytes behind the copy), so both copies can exist at once.
    # A full drive stops the move half way, and Docker and the logs on that drive fail with it. This runs only on a fresh
    # start: on a rerun the half-moved $PLAIN would count files that are already copied.
    NEED=$(du -sb "$FOLDER" | cut -f1)
    NEED=$((NEED + NEED / 50))
    HAVE=$(df -B1 --output=avail "$FOLDER" | tail -n 1)
    [ "$HAVE" -ge "$NEED" ] || { echo "ERROR: $FOLDER needs $NEED bytes free for the encrypted copy (its size plus 2%), and the drive has $HAVE. Free space first." >&2; exit 1; }
    echo "Taking checksums of $FOLDER (this reads every file once)"
    (cd "$FOLDER" && find . -type f -exec sha256sum {} + | sort -k2) > "$SUMS"
    mv "$FOLDER" "$PLAIN"
    mkdir "$FOLDER"
    chown --reference="$PLAIN" "$FOLDER"
    chmod --reference="$PLAIN" "$FOLDER"
  fi
  # The cipher cannot be changed later. A CPU with AES instructions is fastest with the default (AES-GCM);
  # one without (a Raspberry Pi 4, for example) is faster with XChaCha20, which needs gocryptfs 2.2 or later.
  if grep -qw aes /proc/cpuinfo; then CIPHER_OPTION=""; else CIPHER_OPTION="-xchacha"; fi
  mkdir -p "$CIPHER"
  # The mounted folder's top directory shows the cipher folder's owner and mode, so copy them from the folder.
  chown --reference="$FOLDER" "$CIPHER"
  chmod --reference="$FOLDER" "$CIPHER"
  # shellcheck disable=SC2086  # CIPHER_OPTION is empty or one option
  printf '%s\n%s\n' "$PASS" "$PASS" | gocryptfs -init $CIPHER_OPTION "$CIPHER"
  # AES-GCM has no option: gocryptfs uses it when it is told nothing. The docs name the cipher a folder has, so stop if
  # gocryptfs made another one (a changed default) instead of leaving a folder the recovery steps do not describe.
  if [ -n "$CIPHER_OPTION" ]; then WANT=XChaCha20Poly1305; else WANT=GCMIV128; fi
  grep -q "$WANT" "$CIPHER/gocryptfs.conf" || { echo "ERROR: gocryptfs did not make the $WANT cipher this script expects (gocryptfs -info $CIPHER). Delete $CIPHER and report it." >&2; exit 1; }
  echo
  echo "SAVE THE MASTER KEY above in your password manager now, with these settings (gocryptfs -info). Rebuilding"
  echo "gocryptfs.conf from the master key needs the same settings. Copy $CIPHER/gocryptfs.conf off this host too."
  gocryptfs -info "$CIPHER"
fi

# 2. Mount it. unlock.sh gives gocryptfs.conf to the ansible user and runs the after-unlock scripts. It also tries every other
# listed folder and fails for one that is not set up yet, so its exit code says nothing about this folder: the check below does.
if ! mountpoint -q "$FOLDER/."; then
  printf '%s' "$PASS" | "$here/unlock.sh" || true
fi
mountpoint -q "$FOLDER/." || { echo "ERROR: $FOLDER is not mounted." >&2; exit 1; }

# A backup during the move could see a file in neither folder and save a snapshot without it. The backup jobs hold the
# same lock (roles/backup/templates/backup-job.service.j2); it ends with this script. Taken after the unlock: gocryptfs
# keeps the descriptors it starts with, so a lock taken before it would be held for as long as the folder is mounted.
exec 9<"$here"
flock -n 9 || { echo "A backup is running. Run this again when it finishes." >&2; exit 1; }

# 3. Move the files in, then compare checksums. --remove-source-files deletes each source after it copied, but late, so
# step 1 checks for room for both copies. The same command finishes an interrupted move. --inplace leaves no hidden temporary file behind when it is cut off.
# The checksums were taken before the move.
if [ -d "$PLAIN" ]; then
  echo "Moving the files into $FOLDER"
  rsync -aHAX --inplace --remove-source-files "$PLAIN/" "$FOLDER/"
  echo "Comparing checksums"
  if ! diff "$SUMS" <(cd "$FOLDER" && find . -type f -exec sha256sum {} + | sort -k2) >/dev/null; then
    echo "ERROR: the files in $FOLDER do not match the checksums in $SUMS. Nothing is deleted. Run this again, or look at the difference with diff." >&2
    exit 1
  fi
  # Only empty folders are left in $PLAIN. Anything else (a file rsync could not move) stays for you to look at.
  find "$PLAIN" -depth -type d -empty -delete
  if [ -d "$PLAIN" ]; then
    echo "WARNING: $PLAIN still holds files the move did not take. Look at them, then delete them and $SUMS yourself." >&2
  else
    rm -f "$SUMS"
  fi
fi

echo "$FOLDER is encrypted and unlocked. Start the containers that use it."
