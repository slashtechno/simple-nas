#!/bin/bash
# The daily drive check (docs/drive-health.md#if-it-breaks), run by cron as root. It alerts when a drive is fuller than
# <percent>, a filesystem has recorded errors (ext4's error count, btrfs's error counters) or the kernel logged disk errors
# since yesterday. A file on a btrfs drive
# that no longer matches its checksums is replaced with its copy from the newest local backup first, when this host has
# one, so the alert says what was repaired and lists only what still needs you.
# Usage: disk-check.sh [--status] <alert.sh> <resticprofile profiles.yaml> <percent> <mount>...
#   --status: print each drive's state and the damaged files; alert and repair nothing (`just disks <host>`).
# For tests: DISK_CHECK_SYS replaces /sys/fs/ext4, DISK_CHECK_LOG a command that prints the kernel log,
# DISK_CHECK_BTRFS_MOUNTS the btrfs mount points (one per line).
set -uo pipefail
export PATH="$PATH:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"   # after the caller's PATH, so a test's fake tools come first
status=false
if [ "${1:-}" = --status ]; then status=true; shift; fi
alert="$1"
profiles="$2"
full_percent="$3"
shift 3   # the rest: the mount points to check for space
sys="${DISK_CHECK_SYS:-/sys/fs/ext4}"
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

# How full each drive is. A missing drive fails after its mount timeout and is skipped: the deploy and the kernel log
# report it.
for mount in "$@"; do
  used=$(df --output=pcent "$mount/." 2> /dev/null | tail -n 1 | tr -dc 0-9)
  [ -n "$used" ] || continue
  $status && echo "space $mount: $used% used"
  if [ "$used" -ge "$full_percent" ]; then
    problems+="$mount is $used% full. "
  fi
done

# 25 hours, so each daily run overlaps the last one.
if [ -n "${DISK_CHECK_LOG:-}" ]; then
  log=$($DISK_CHECK_LOG)
else
  log=$(journalctl _TRANSPORT=kernel --since -25h -q -o cat)
fi
errors=$(printf '%s\n' "$log" | grep -E 'I/O error|EXT4-fs error|critical (medium|target) error' || true)
# A USB drive that vanishes (unplugged, switched off, or a cable or power fault) fails the writes in flight, so the errors
# are reported with the disconnect, which is their likely cause.
disconnects=$(printf '%s\n' "$log" | grep -cE 'usb [0-9.-]+: USB disconnect' || true)
if [ -n "$errors" ] && [ "$disconnects" -gt 0 ]; then
  problems+="A USB device disconnected since yesterday ($disconnects times), and $(printf '%s\n' "$errors" | grep -c '') disk errors followed, first: $(printf '%s\n' "$errors" | head -n 1). If no one unplugged or switched off a drive, check its cable and power. "
elif [ -n "$errors" ]; then
  problems+="$(printf '%s\n' "$errors" | grep -c '') disk errors in the kernel log since yesterday, first: $(printf '%s\n' "$errors" | head -n 1). "
fi

# The files on a btrfs drive that a scrub or a read found damaged, and that still fail to read (a repaired one reads).
# A scrub logs the path from the drive's top folder; a read logs only the inode number, which btrfs turns into a path.
damaged_files() {
  printf '%s\n' "$log" | grep -E 'BTRFS .*(checksum error at .*\(path: |csum failed root )' | while read -r line; do
    device=$(sed -n 's/.*(device \([^) ]*\).*/\1/p' <<< "$line")   # "(device sda1)", or "(device sda1 state EA)"
    mount=$(findmnt -rn -S "/dev/$device" -o TARGET | head -n 1)
    [ -n "$mount" ] || continue
    if [[ $line == *"(path: "* ]]; then
      echo "$mount/$(sed -n 's/.*(path: \(.*\))$/\1/p' <<< "$line")"
    else
      btrfs inspect-internal inode-resolve "$(sed -n 's/.* ino \([0-9]*\) .*/\1/p' <<< "$line")" "$mount" 2> /dev/null
    fi
  done | sort -u | while read -r file; do
    if [ -f "$file" ] && ! cat -- "$file" > /dev/null 2>&1; then echo "$file"; fi
  done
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

repaired=() unrepaired=()
while read -r file; do
  [ -n "$file" ] || continue
  if ! $status && [ -r "$profiles" ] && restore_file "$file"; then
    repaired+=("$file")
  else
    unrepaired+=("$file")
  fi
done <<< "$(damaged_files)"

# How many of the files given are on $mount (a mount at / included).
under() { printf '%s\n' "$@" | awk -v p="${mount%/}/" 'index($0, p) == 1 { n++ } END { print n + 0 }'; }

# btrfs keeps a count of each drive's read, write and checksum errors until `btrfs device stats -z` clears it. Once every
# damaged file on a drive is repaired its count is cleared, so a count stands for damage that still needs someone.
while read -r mount; do
  [ -n "$mount" ] || continue
  if stats=$(btrfs device stats --check "$mount" 2>&1); then
    $status && echo "btrfs $mount: no recorded errors"
    continue
  fi
  counts=$(printf '%s\n' "$stats" | grep -v ' 0$' | tr '\n' ' ')
  $status && echo "btrfs $mount: $counts"
  left=$(under ${unrepaired[@]+"${unrepaired[@]}"})
  fixed=$(under ${repaired[@]+"${repaired[@]}"})
  if [ "$left" -eq 0 ] && [ "$fixed" -gt 0 ]; then
    btrfs device stats -z "$mount" > /dev/null
  elif [ "$left" -eq 0 ]; then
    problems+="btrfs on $mount has recorded errors (${counts}) and the kernel log names no damaged file: run 'sudo btrfs scrub start -B $mount' to find them. "
  fi
done <<< "${DISK_CHECK_BTRFS_MOUNTS-$(findmnt -rn -t btrfs -o TARGET)}"

if [ ${#unrepaired[@]} -gt 0 ]; then
  if $status; then
    echo "Damaged files:"
    printf '  %s\n' "${unrepaired[@]}"
  else
    problems+="${#unrepaired[@]} damaged files are not in the local backup, or changed since it, and need you: $(printf '%s ' "${unrepaired[@]:0:5}"). "
  fi
fi
if [ ${#repaired[@]} -gt 0 ]; then
  problems+="Repaired ${#repaired[@]} damaged files from the backup: $(printf '%s ' "${repaired[@]:0:5}"). A drive that keeps damaging files is failing: check its SMART. "
fi

$status && exit 0
if [ -z "$problems" ]; then
  echo "No full drive, filesystem or disk errors."
  exit 0
fi
"$alert" system drives "Drive problems on $(hostname)" "$problems(docs/drive-health.md#if-it-breaks)"
exit 1
