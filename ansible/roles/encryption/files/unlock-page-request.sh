#!/bin/bash
# Ansible-managed (roles/encryption): systemd runs one copy of this, as root, for each connection to the unlock page's socket
# (unlock-page.socket). The connection is both its input and its output.
# The page sends one word. Nothing from the connection is run, expanded or put in a command line: the word is only compared with three
# fixed strings, and each match runs a fixed command. Anything else is refused. For unlock, the line after the word is the
# passphrase the owner typed. It goes to unlock.sh on standard input (a pipe, so it is in no file, argument or environment
# variable) and is not kept: no passphrase is stored on this host. The last line sent back is "exit N", the exit code of the command.
set -uo pipefail
here=$(dirname "$(readlink -f "$0")")

# At most 16 characters, so a long input cannot fill memory. "|| true": a closed connection or a timeout leaves the word empty.
IFS= read -r -t 10 -n 16 word || true

case "$word" in
  unlock)
    # At most 1024 characters, on one line. "|| true": a closed connection or a timeout leaves it empty.
    IFS= read -r -t 10 -n 1024 pass || true
    if [ -n "$pass" ]; then
      printf '%s' "$pass" | "$here/unlock.sh"
    else
      echo "no passphrase sent" >&2; false
    fi ;;
  lock) "$here/unlock.sh" --lock </dev/null ;;
  status) "$here/unlock.sh" --status </dev/null ;;
  *) echo "unknown request" >&2; false ;;
esac
status=$?   # must stay the first line after esac: it is the exit code of the request
echo "exit $status"
# Read and discard the rest of the input before the script ends. Closing a connection that still holds unread data makes Linux
# reset it, and the reset can destroy the reply above. The page closes its side after sending, so this ends at once. A client
# that never closes, or sends without end, is cut off by the 5 second wait and the cap of 256 reads (1 MiB).
for _ in {1..256}; do IFS= read -r -t 5 -n 4096 _ || break; done
