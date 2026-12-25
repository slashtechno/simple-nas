#!/bin/bash
# Ansible-managed (roles/backup). Run as root by backup-alert@<unit>.service when a backup job failed:
# backup-alert.sh <unit> alerts with the first errors of that run, so the alert says why without a login.
here=$(dirname "$(readlink -f "$0")")
unit="$1"
run=$(systemctl show -P InvocationID "$unit.service")   # systemd's ID of the unit's last start, so an older failure is not quoted
log=$(journalctl "_SYSTEMD_INVOCATION_ID=$run" -o cat --no-pager)
errors=$(grep -iE 'error|fatal' <<<"$log" | head -n 5)
"$here/alert.sh" system backup "backup failed" "$unit failed. Log: journalctl -u $unit (docs/backups.md#if-it-breaks)
$(tail -c 1500 <<<"${errors:-$log}")"   # tail: ntfy turns a message over 4 KB into an attachment
