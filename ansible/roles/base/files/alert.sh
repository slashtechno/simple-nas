#!/bin/bash
# Ansible-managed (roles/base). Usage: alert.sh <sender> <log tag> <title> <message>
# Run by a failed backup job, the daily disk check and the connectivity watchdog (sender system), and by unlock.sh (sender unlock). Writes the message
# to the system log under the tag, then sends it to the ntfy destination that sender's *_alert_to setting names, if it names one.
# shellcheck disable=SC2154  # alert.conf sets host and the urls, users and passwords
here=$(dirname "$(readlink -f "$0")")
sender="$1" tag="$2" title="$3" message="$4"
logger -t "$tag" "$message"
# host, and each sender's url, user and password (url "" sends nothing). The deploy writes it from ntfy_destinations and *_alert_to.
# shellcheck source=/dev/null
. "$here/alert.conf" || { logger -t "$tag" "alert.sh: cannot read $here/alert.conf"; exit 1; }
case "$sender" in
  system) url="$system_url" user="$system_user" password="$system_password" ;;
  unlock) url="$unlock_url" user="$unlock_user" password="$unlock_password" ;;
  *) logger -t "$tag" "alert.sh: unknown sender $sender"; exit 1 ;;
esac
[ -n "$url" ] || exit 0
auth=()
[ -z "$user" ] || auth=(--user "$user:$password")
# The send must never fail the job or hang it: --max-time stops a stuck connection. --fail makes a refused alert (a wrong
# password is HTTP 401) an error, and the `||` writes it, with curl's reason, to the system log beside the alert.
if ! error=$(curl --silent --show-error --fail --max-time 15 "${auth[@]}" \
  -H "Title: $host: $title" -H "Priority: high" \
  --data-raw "$message" "$url" 2>&1 >/dev/null); then
  logger -t "$tag" "the alert could not be sent to ntfy: $error"
fi
