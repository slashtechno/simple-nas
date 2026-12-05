#!/bin/bash
# Sends one alert when a filesystem has recorded errors (ext4 or btrfs), or the kernel logged disk errors in the last day: the signs
# of a failing drive, cable or USB bridge (docs/drives.md#corruption). Run daily by cron, as root.
# Usage: disk-check.sh <path of alert.sh>
# For tests: DISK_CHECK_SYS replaces /sys/fs/ext4, DISK_CHECK_LOG a command that prints the kernel log,
# DISK_CHECK_BTRFS_MOUNTS the btrfs mount points (one per line).
set -uo pipefail
alert="$1"
sys="${DISK_CHECK_SYS:-/sys/fs/ext4}"
problems=""

# The kernel counts each error it finds on an ext4 filesystem, root drive included, and keeps the count on the drive
# until e2fsck clears it. So this alerts every day until the filesystem is checked.
for file in "$sys"/*/errors_count; do
  [ -r "$file" ] || continue
  count=$(cat "$file")
  if [ "$count" -gt 0 ]; then
    problems+="$(basename "$(dirname "$file")") has recorded $count filesystem errors. "
  fi
done

if [ -n "${DISK_CHECK_LOG:-}" ]; then
  log=$($DISK_CHECK_LOG)
else
  log=$(journalctl _TRANSPORT=kernel --since -24h -q -o cat)
fi
errors=$(printf '%s\n' "$log" | grep -E 'I/O error|EXT4-fs error|BTRFS error|checksum error|csum failed|critical (medium|target) error' || true)
if [ -n "$errors" ]; then
  problems+="$(printf '%s\n' "$errors" | grep -c '') disk errors in the kernel log since yesterday, first: $(printf '%s\n' "$errors" | head -n 1). "
fi

# btrfs keeps a count of each drive's read, write and checksum errors until `btrfs device stats -z` clears it, so a
# monthly scrub's finding is still seen after the kernel log has moved on.
while read -r mount; do
  [ -n "$mount" ] || continue
  if ! stats=$(btrfs device stats --check "$mount" 2>&1); then
    problems+="btrfs on $mount has recorded errors: $(printf '%s\n' "$stats" | grep -v ' 0$' | tr '\n' ' ')"
  fi
done <<< "${DISK_CHECK_BTRFS_MOUNTS-$(findmnt -rn -t btrfs -o TARGET)}"

if [ -z "$problems" ]; then
  echo "No filesystem or disk errors."
  exit 0
fi
"$alert" system drives "Disk errors on $(hostname)" "$problems(docs/troubleshooting.md#a-filesystem-reported-errors)"
exit 1
