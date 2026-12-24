#!/bin/bash
# Ansible-managed (roles/base).
# The daily drive check (docs/drive-health.md#if-it-breaks), run as root by disk-check.timer. It alerts when a drive is
# fuller than full_percent, a filesystem has recorded errors (ext4's error count, btrfs's error counters) or the kernel logged
# disk errors since the last check. A file on a btrfs drive that fails its checksums or cannot be read is replaced with its copy
# from the newest local backup first, when this host has one, so the alert says what was repaired and lists only what
# still needs you. A damaged file inside an encrypted folder is restored under its readable name while the folder is
# unlocked (gocryptfs names it through its control socket); a locked folder's is left for you. When btrfs counted errors
# but the kernel log names no file, it starts a scrub, which reads every block and logs each damaged file for the next check.
# Usage: disk-check.sh [--status]
#   --status: print each drive's state and the damaged files; alert and repair nothing (`just disks <host>`).
# For tests (tests/test_disk_check.py):
#   DISK_CHECK_FSTAB         replaces /etc/fstab
#   DISK_CHECK_SOCKETS       replaces /run/gocryptfs
#   DISK_CHECK_SYS           replaces /sys/fs/ext4
#   DISK_CHECK_LOG           a command that prints the kernel log
#   DISK_CHECK_BTRFS_MOUNTS  the btrfs mount points, one per line
#   DISK_CHECK_STATE         replaces /var/lib/disk-check
set -uo pipefail
export PATH="$PATH:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"   # after the caller's PATH, so a test's fake tools come first
status=false
if [ "${1:-}" = --status ]; then status=true; shift; fi
here=$(dirname "$(readlink -f "$0")")
alert="$here/alert.sh"
profiles="$here/profiles.yaml"   # the backup's, to restore damaged files from
full_percent=90   # a drive at least this full, in percent, is reported
ctlsock_dir="${DISK_CHECK_SOCKETS:-/run/gocryptfs}"   # the encrypted folders' control sockets (unlock.sh)
# Checked for space: the root drive, and each drive a deploy mounts, whose line in /etc/fstab has x-systemd.automount
# (roles/storage). \040 is how fstab writes a space.
mounts=(/)
while IFS= read -r mount; do
  mounts+=("$mount")
done < <(awk '!/^#/ && $4 ~ /x-systemd.automount/ { gsub(/\\040/, " ", $2); print $2 }' "${DISK_CHECK_FSTAB:-/etc/fstab}")
sys="${DISK_CHECK_SYS:-/sys/fs/ext4}"
# What the next run needs to know: last-run, when the last check started; damaged, the damaged files not yet repaired
# (the kernel log names each only once); scrub_<mount>, the scrub this check started or found clean for a drive.
state="${DISK_CHECK_STATE:-/var/lib/disk-check}"
# Root only: the list of damaged files names files inside encrypted folders, though only by their encrypted names.
$status || (umask 077 && mkdir -p "$state")
problems=""

# The kernel counts each error it finds on an ext4 filesystem, root drive included, and keeps the count on the drive
# until e2fsck clears it. So this alerts every day until the filesystem is checked.
for file in "$sys"/*/errors_count; do
  [ -r "$file" ] || continue
  count=$(cat "$file")
  $status && echo "ext4  $(basename "$(dirname "$file")"): $count recorded errors"
  if [ "$count" -gt 0 ]; then
    problems+="$(basename "$(dirname "$file")") has recorded $count filesystem errors. "
  fi
done

# How full each drive is. A missing drive fails after its mount timeout (opening "$mount/." mounts an automounted drive)
# and is reported, so a host without backups hears of it too.
for mount in "${mounts[@]}"; do
  used=$(df --output=pcent "$mount/." 2> /dev/null | tail -n 1 | tr -dc 0-9)
  if [ -z "$used" ]; then
    $status && echo "space $mount: NOT MOUNTED"
    problems+="$mount is not mounted. "
    continue
  fi
  $status && echo "space $mount: $used% used"
  if [ "$used" -ge "$full_percent" ]; then
    problems+="$mount is $used% full. "
  fi
done

# Since the last check started, so a check that runs late (the host was off) still reads what was logged before the
# shutdown (the base role keeps the log on disk); 25 hours before the first one.
since=-25h
[ -s "$state/last-run" ] && since="@$(cat "$state/last-run")"
started=$(date +%s)
if [ -n "${DISK_CHECK_LOG:-}" ]; then
  log=$($DISK_CHECK_LOG)
else
  log=$(journalctl _TRANSPORT=kernel --since "$since" -q -o cat)
fi
errors=$(printf '%s\n' "$log" | grep -E 'I/O error|EXT4-fs error|critical (medium|target) error' || true)
# A USB drive that vanishes (unplugged, switched off, or a cable or power fault) fails the writes in flight, so the errors
# are reported with the disconnect, which is their likely cause.
disconnects=$(printf '%s\n' "$log" | grep -cE 'usb [0-9.-]+: USB disconnect' || true)
# The kernel's names for the failing drives ("dev sdb", "device sda1"): with several drives, the alert says which.
devices=$(printf '%s\n' "$errors" | grep -oE 'dev(ice)? (sd|nvme|mmcblk|vd|hd)[a-z0-9]*' | awk '{print $2}' | sort -u | paste -sd, -)
if [ -n "$errors" ] && [ "$disconnects" -gt 0 ]; then
  problems+="A USB device disconnected since the last check ($disconnects times), and $(printf '%s\n' "$errors" | grep -c '') disk errors followed on ${devices:-a drive}, first: $(printf '%s\n' "$errors" | head -n 1). If no one unplugged or switched off a drive, check its cable and power. "
elif [ -n "$errors" ]; then
  problems+="$(printf '%s\n' "$errors" | grep -c '') disk errors on ${devices:-a drive} in the kernel log since the last check, first: $(printf '%s\n' "$errors" | head -n 1). "
fi
$status && echo "kernel: $(printf '%s\n' "$errors" | grep -c .) disk errors on ${devices:-no drive}, $disconnects USB disconnects since the last check"

# The files on a btrfs drive that a scrub or a read found damaged, since the last check or still listed from an earlier
# one, and that still fail to read (a repaired, restored or deleted one drops off).
# A scrub logs the path from the drive's top folder, for a block that fails its checksum ("checksum error") and for one the
# drive cannot read ("i/o error"); a read logs only the inode number, which btrfs turns into a path.
damaged_files() {
  printf '%s\n' "$log" | grep -E 'BTRFS .*((checksum|i/o) error at .*\(path: |csum failed root )' | while read -r line; do
    device=$(sed -n 's/.*(device \([^) ]*\).*/\1/p' <<< "$line")   # "(device sda1)", or "(device sda1 state EA)"
    mount=$(findmnt -rn -S "/dev/$device" -o TARGET | head -n 1)
    [ -n "$mount" ] || continue
    if [[ $line == *"(path: "* ]]; then
      echo "$mount/$(sed -n 's/.*(path: \(.*\))$/\1/p' <<< "$line")"
    else
      btrfs inspect-internal inode-resolve "$(sed -n 's/.* ino \([0-9]*\) .*/\1/p' <<< "$line")" "$mount" 2> /dev/null
    fi
  done | cat - "$state/damaged" 2> /dev/null | sort -u | while read -r file; do
    if [ -f "$file" ] && ! cat -- "$file" > /dev/null 2>&1; then echo "$file"; fi
  done
}

# A file under <parent>/.<name>.gocryptfs/ is the encrypted form of a file in the encrypted folder <parent>/<name>
# (docs/encryption.md). While the folder is unlocked, gocryptfs prints its readable name when asked on the folder's control
# socket. Prints nothing for a locked folder or a file gocryptfs keeps for itself (gocryptfs.diriv).
plain_file() {
  local file=$1 folder sock name
  [[ $file =~ ^(.*)/\.([^/]+)\.gocryptfs/(.*)$ ]] || return 0
  folder="${BASH_REMATCH[1]}/${BASH_REMATCH[2]}"
  sock="$ctlsock_dir$folder.sock"
  [ -S "$sock" ] || return 0
  name=$(printf '%s\n' "${BASH_REMATCH[3]}" | gocryptfs-xray -decrypt-paths "$sock" 2> /dev/null) || return 0
  [ -n "$name" ] && printf '%s/%s\n' "$folder" "$name"
}

# Restores one file from the newest snapshot of the local backup into a folder on the same drive, checks it (--verify),
# then moves it over the damaged file, but only when the backup's copy has the same size and modification time: the file
# rotted without being changed since. A file changed since the backup (a live database, an edited document) is left for
# a person, so nothing silently goes back to an older version. --no-cache: root must not write into the backup user's
# restic cache. The name is escaped, as --include reads [ ] * ? as a pattern.
size() { ls -ln -- "$1" | awk '{print $5}'; }   # from the file's metadata: a damaged file may not open

restore_file() {
  local file="$1" mount tmp result
  mount=$(findmnt -rn -T "$file" -o TARGET)
  tmp="$mount/.disk-check-restore"
  rm -rf "$tmp"
  resticprofile -c "$profiles" local.restore latest --no-cache --include "$(sed 's/[][*?\\]/\\&/g' <<< "$file")" --target "$tmp" --verify > /dev/null 2>&1 \
    && [ -f "$tmp$file" ] && [ "$(size "$tmp$file")" = "$(size "$file")" ] \
    && ! [ "$tmp$file" -nt "$file" ] && ! [ "$tmp$file" -ot "$file" ] && mv -f -- "$tmp$file" "$file"
  result=$?
  rm -rf "$tmp"
  return $result
}

# kept: each damaged file not repaired, as the kernel log names it. A file in an encrypted folder keeps its encrypted
# name there, so its readable name is never written to the root drive.
repaired=() unrepaired=() kept=()
while read -r file; do
  [ -n "$file" ] || continue
  plain=$(plain_file "$file")
  if ! $status && [ -r "$profiles" ] && restore_file "${plain:-$file}"; then
    repaired+=("${plain:-$file}")
  else
    unrepaired+=("${plain:-$file}")
    kept+=("$file")
  fi
done <<< "$(damaged_files)"

# under <mount> <file>...: how many of the files are under the mount (a mount at / counts every file).
under() { local mount=$1; shift; printf '%s\n' "$@" | awk -v p="${mount%/}/" 'index($0, p) == 1 { n++ } END { print n + 0 }'; }

# btrfs keeps a count of each drive's read, write and checksum errors until `btrfs device stats -z` clears it. Once every
# damaged file on a drive is repaired its count is cleared, so a count stands for damage that still needs someone. A count
# with no damaged file starts one scrub, which reads every block and logs each damaged file for the next check. A scrub
# that finished and could fix everything clears the count: the errors left no damage (a write cut short by a USB
# disconnect, say). Counts that come back after that start no second scrub (the monthly one reads every block again); one
# with damage it could not fix and ties to no file (btrfs's own metadata) is left for you.
while read -r mount; do
  [ -n "$mount" ] || continue
  stamp="$state/scrub${mount//\//_}"   # line 1: started or clean; line 2: that scrub's start time, or the one before it
  if stats=$(btrfs device stats --check "$mount" 2>&1); then
    $status && echo "btrfs $mount: no recorded errors"
    $status || rm -f "$stamp"
    continue
  fi
  counts=$(printf '%s\n' "$stats" | grep -v ' 0$' | tr '\n' ' ')
  scrub=$(btrfs scrub status -R "$mount" 2> /dev/null)
  scrub_state=$(sed -n 's/^Status: *//p' <<< "$scrub")
  scrub_started=$(sed -n 's/^Scrub started: *//p' <<< "$scrub")
  unfixed=$(sed -n 's/^[[:space:]]*uncorrectable_errors: *//p' <<< "$scrub")
  stamp_kind=$(sed -n 1p "$stamp" 2> /dev/null)
  # A scrub newer than the one the stamp names has finished: the one this check started, or the monthly one.
  newer=false
  [ -f "$stamp" ] && [ "$scrub_state" = finished ] && [ "$(sed -n 2p "$stamp")" != "$scrub_started" ] && newer=true
  $status && echo "btrfs $mount: $counts(last scrub: ${scrub_state:-none})"
  # ${a[@]+...}: an empty array is "unset" to bash before 4.4 (macOS runs the tests with 3.2).
  left=$(under "$mount" ${unrepaired[@]+"${unrepaired[@]}"})
  fixed=$(under "$mount" ${repaired[@]+"${repaired[@]}"})
  if [ "$left" -eq 0 ] && [ "$fixed" -gt 0 ]; then
    $status || { btrfs device stats -z "$mount" > /dev/null; rm -f "$stamp"; }
  elif [ "$left" -gt 0 ] || [ "$scrub_state" = running ]; then
    :   # the damaged files are reported below; a running scrub logs what it finds for the next check
  elif $newer && [ "${unfixed:-0}" -gt 0 ]; then
    problems+="btrfs on $mount has recorded errors (${counts}), and a scrub found $unfixed it could not fix in no file the kernel log names (btrfs metadata): see 'sudo btrfs scrub status $mount'. "
  elif $newer; then
    $status || { btrfs device stats -z "$mount" > /dev/null; printf 'clean\n%s\n' "$scrub_started" > "$stamp"; }
    problems+="btrfs on $mount had recorded errors (${counts}); a scrub read every block and found no damage left, so the count is cleared. If it comes back, check the drive's cable, power and SMART. "
  elif [ "$stamp_kind" = clean ]; then
    problems+="btrfs on $mount has recorded errors again (${counts}) since a scrub found it clean, and the kernel log names no damaged file: check the drive's cable, power and SMART. The monthly scrub reads every block again. "
  # systemd-run: the scrub outlives this job, whose processes systemd stops when it ends; --collect removes a failed
  # scrub's unit too, so a later one can start; idle, as btrfsmaintenance's scrub, so the apps go first.
  elif ! $status && systemd-run --quiet --collect -p IOSchedulingClass=idle --description "btrfs scrub of $mount (disk-check)" \
         btrfs scrub start -B "$mount"; then
    printf 'started\n%s\n' "$scrub_started" > "$stamp"
    problems+="btrfs on $mount has recorded errors (${counts}) and the kernel log names no damaged file, so a scrub started to read every block; the next check repairs what it finds. "
  else
    problems+="btrfs on $mount has recorded errors (${counts}) and the kernel log names no damaged file: run 'sudo btrfs scrub start -B $mount' to find them. "
  fi
done <<< "${DISK_CHECK_BTRFS_MOUNTS-$(findmnt -rn -t btrfs -o TARGET)}"

if [ ${#unrepaired[@]} -gt 0 ]; then
  if $status; then
    echo "Damaged files:"
    printf '  %s\n' "${unrepaired[@]}"
  else
    problems+="${#unrepaired[@]} damaged files are not in the local backup, or changed since it, and need you: $(printf '%s ' "${unrepaired[@]:0:5}"). The same is reported when the backup could not be read. "
  fi
fi
if [ ${#repaired[@]} -gt 0 ]; then
  problems+="Repaired ${#repaired[@]} damaged files from the backup: $(printf '%s ' "${repaired[@]:0:5}"). A drive that keeps damaging files is failing: check its SMART. "
fi

$status && exit 0
printf '%s' "$started" > "$state/last-run"
printf '%s\n' ${kept[@]+"${kept[@]}"} > "$state/damaged"
if [ -z "$problems" ]; then
  echo "No full drive, filesystem or disk errors."
  exit 0
fi
"$alert" system drives "drive problems" "$problems(docs/drive-health.md#if-it-breaks)"
exit 1
