#!/bin/bash
# Ansible-managed (roles/encryption). Run after every boot: sudo /opt/stacks/scripts/unlock.sh   (--status: show what is locked)
# --lock stops the containers that use the folders and unmounts them (the next unlock starts those again).
# --alert [how to unlock], run by unlock-alert.timer, sends an alert while a folder is locked (docs/encryption.md#unlock-after-a-boot).
# Asks for the passphrase once (only if a folder is locked) and mounts each encrypted folder. If it mounted any, it
# runs every *.sh in after-unlock.d beside this script, in name order, giving each the folders it mounted (docs/encryption.md).
# The deploy installs 00-containers.sh there; your own start commands go beside it.
# The passphrase can also arrive on stdin (`printf %s "$PASS" | sudo unlock.sh`), so another program can run this script.
# No -e: a folder that fails must not stop the others, so each step is checked where it can fail.
set -uo pipefail

here=$(dirname "$(readlink -f "$0")")
hooks="$here/after-unlock.d"
containers="$hooks/00-containers.sh"        # stops, lists and restarts the containers that use a folder
stopped_file="$here/.stopped-for-lock"      # the containers the last lock stopped

# The folders to unlock: encrypted_folders, which the deploy writes to this file, one path per line.
FOLDERS=()
while IFS= read -r folder; do FOLDERS+=("$folder"); done <"$here/encrypted-folders"
[ -n "${FOLDERS[*]:-}" ] || { echo "ERROR: $here/encrypted-folders is missing or empty. Deploy encryption." >&2; exit 1; }

# The hidden folder beside a folder that holds its encrypted files: /mnt/data/photos has /mnt/data/.photos.gocryptfs.
cipher_of() { echo "$(dirname "$1")/.$(basename "$1").gocryptfs"; }

PASS=""
MOUNTED=()   # the folders this run mounted
FAILED=0
LOCKED=()    # --status, --alert: the folders that are locked
MISSING=()   # --alert: the folders with no encrypted files (never set up, or the drive is not mounted)

# Asked at the first locked folder, so an unlocked host never prompts.
ask_passphrase() {
  if [ -z "$PASS" ]; then
    # Input from a pipe without a final newline still sets PASS, but read returns failure.
    IFS= read -rsp "gocryptfs passphrase: " PASS || true
    echo
    if [ -z "$PASS" ]; then
      echo "ERROR: no passphrase given." >&2
      exit 1
    fi
  fi
}

# One line per folder: unlocked, locked, or no encrypted files found.
show_state() {
  local mount=$1 cipher
  cipher=$(cipher_of "$mount")
  # The trailing "/." opens the path, as the backup's checks do (roles/backup/templates/backup-before.sh.j2): mountpoint -q
  # on the bare path can succeed on the automount placeholder of a missing drive.
  if mountpoint -q "$mount/."; then
    echo "unlocked      $mount"
  elif [ ! -d "$cipher" ]; then
    echo "no files      $mount ($cipher does not exist: never set up, or its drive is not mounted)"
    MISSING+=("$mount")
  else
    echo "LOCKED        $mount"
    LOCKED+=("$mount")
  fi
}

# Only these four are accepted: whatever calls this, the unlock page's request script included, cannot make it do anything else.
case "${1:-}" in
  "" | --status | --lock | --alert) ;;
  *) echo "usage: unlock.sh [--status | --lock | --alert]" >&2; exit 2 ;;
esac

if [ "${1:-}" = "--lock" ]; then
  MOUNTED_NOW=()
  for mount in "${FOLDERS[@]}"; do
    mountpoint -q "$mount/." && MOUNTED_NOW+=("$mount")
  done
  if [ -z "${MOUNTED_NOW[*]:-}" ]; then echo "Already locked."; exit 0; fi
  # A backup reads these folders. Unmounting under it makes files vanish, and restic would save a snapshot without them.
  # The backup jobs hold the same lock (roles/backup/templates/backup-job.service.j2). The lock ends with this script.
  exec 9<"$here"
  flock -n 9 || { echo "A backup is running. Lock again when it finishes." >&2; exit 1; }
  if [ -x "$containers" ]; then
    "$containers" --stop "${MOUNTED_NOW[@]}" || FAILED=1
  fi
  for mount in "${MOUNTED_NOW[@]}"; do
    if umount "$mount"; then
      echo "Locked $mount"
    else
      echo "ERROR: could not unmount $mount. What still uses it (a shell whose current folder is inside counts):" >&2
      fuser -vm "$mount" 2>&1 | grep -v " kernel mount $mount\$" >&2
      FAILED=1
    fi
  done
  [ "$FAILED" = 0 ] || echo "The containers stopped for the lock stay stopped. Close what holds the folder and lock again, or unlock to start them." >&2
  exit "$FAILED"
fi

if [ "${1:-}" = "--alert" ]; then
  for mount in "${FOLDERS[@]}"; do show_state "$mount" >/dev/null; done
  [ -n "${LOCKED[*]:-}${MISSING[*]:-}" ] || exit 0
  HOW="${2:-Run on the host: sudo $here/unlock.sh}"   # unlock-alert.service gives the unlock page's address when there is one
  MESSAGE=""
  [ -z "${LOCKED[*]:-}" ] || MESSAGE="Locked, waiting for the passphrase: ${LOCKED[*]}. "
  [ -z "${MISSING[*]:-}" ] || MESSAGE="${MESSAGE}No encrypted files found (the drive is not mounted, or it was never set up): ${MISSING[*]}. "
  MESSAGE="${MESSAGE}Containers that use them stay down. $HOW"
  "$here/alert.sh" unlock unlock "encrypted folders need attention" "$MESSAGE"
  exit 0
fi

if [ "${1:-}" = "--status" ]; then
  for mount in "${FOLDERS[@]}"; do show_state "$mount"; done
  if [ -n "${LOCKED[*]:-}" ] && [ -x "$containers" ]; then
    echo "Containers that use a locked folder (restarted or started when it unlocks):"
    "$containers" -n "${LOCKED[@]}"
  fi
  exit 0
fi

# Software that started while a folder was locked still sees it empty. After mounting, the scripts restart it. This
# runs when the script ends, even when a later folder fails, so folders mounted before the failure do not leave stale
# software behind. Each script gets the mounted folders as arguments. A loop over *.sh, not run-parts: run-parts skips names with a dot, such as
# my.start.sh. A script that fails does not stop the others, and the unlock then exits with an error.
finish() {
  local status=$?
  if [ -n "${MOUNTED[*]:-}" ]; then
    shopt -s nullglob
    for script in "$hooks"/*.sh; do
      echo "Running $(basename "$script")"
      if ! bash "$script" "${MOUNTED[@]}"; then
        echo "ERROR: $(basename "$script") failed." >&2
        [ "$status" = 0 ] && status=1
      fi
    done
  elif [ "$status" = 0 ] && [ -s "$stopped_file" ]; then
    # A lock that failed on a busy folder stopped containers and left the folder mounted: every folder is unlocked, so they
    # must start. An unlock that failed (wrong passphrase, missing drive) leaves them stopped, as the lock left them.
    bash "$containers" || status=1
  fi
  exit "$status"
}
trap finish EXIT

# Returns 1 for a folder that cannot be unlocked (the others carry on). Exits for a wrong or missing passphrase,
# which would fail every folder.
unlock_folder() {
  local mount=$1 cipher user rc
  cipher=$(cipher_of "$mount")
  # gocryptfs writes gocryptfs.conf as root with mode 0400 (at init, and again at every -passwd), so the backup user could
  # not read it and every backup would fail on it. The backups keep the conf (docs/encryption.md), so give it to
  # the Ansible user, who runs them and owns this script's folder. Done on every run, mounted or not, so running this after a -passwd repairs it.
  if [ -e "$cipher/gocryptfs.conf" ]; then
    user=$(stat -c %U "$here")
    chown "$user" "$cipher/gocryptfs.conf" || echo "WARNING: could not give $cipher/gocryptfs.conf to $user, so backups cannot read it." >&2
  fi
  mountpoint -q "$mount/." && return 0
  # Checked before the prompt, so a folder that was never set up, or whose drive is not mounted, says so.
  if [ ! -d "$cipher" ]; then
    echo "ERROR: $cipher does not exist. Either $mount was never set up (docs/encryption.md#set-up-a-folder) or its drive is not mounted." >&2
    return 1
  fi
  if [ ! -d "$mount" ]; then
    echo "ERROR: $mount does not exist. Is $(dirname "$mount") mounted?" >&2
    return 1
  fi
  ask_passphrase
  echo "Unlocking $mount"
  # The folder must be empty: files left in it would be hidden by the mount. Move them away first (docs/encryption.md).
  if [ -n "$(ls -A "$mount")" ]; then
    echo "ERROR: $mount is not empty. Move its files away, then run this again (docs/encryption.md)." >&2
    return 1
  fi
  # While locked, the empty folder is immutable: nothing can be created in it, so a container or a deploy that
  # runs before the unlock fails with "Operation not permitted" instead of filling the drive underneath.
  # The flag stays on the folder across reboots (to remove it: chattr -i) and does not touch the decrypted files.
  # Not every filesystem supports it (it needs ext4, xfs or btrfs), so warn rather than refuse to mount the folder.
  if ! chattr +i "$mount"; then
    echo "WARNING: $mount does not support the immutable flag, so nothing stops plain files being written into it while it is locked (docs/encryption.md)." >&2
  fi
  # -allow_other lets containers, which run as other user ids, read the files. Never -nonempty.
  # -ctlsock: gocryptfs answers on this socket with the readable name of an encrypted file, so the daily disk check can
  # repair a damaged file inside the folder (gocryptfs-xray -decrypt-paths). Named after the folder: /mnt/a/b has /run/gocryptfs/mnt/a/b.sock.
  sock="/run/gocryptfs$mount.sock"
  mkdir -p "$(dirname "$sock")"
  gocryptfs -allow_other -ctlsock "$sock" "$cipher" "$mount" <<<"$PASS" >/dev/null
  rc=$?
  if [ "$rc" = 12 ]; then
    echo "ERROR: wrong passphrase for $mount." >&2
    exit 12
  elif [ "$rc" != 0 ]; then
    echo "ERROR: gocryptfs failed on $mount (exit $rc)." >&2
    return 1
  fi
  MOUNTED+=("$mount")
}

# Root only: the sockets give out the folders' file names.
install -d -m 700 /run/gocryptfs
for mount in "${FOLDERS[@]}"; do
  unlock_folder "$mount" || FAILED=1
done

if [ -z "${MOUNTED[*]:-}" ] && [ "$FAILED" = 0 ]; then
  echo "Already unlocked."
fi
exit "$FAILED"
