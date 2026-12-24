#!/bin/bash
# Ansible-managed (roles/encryption): the deploy rewrites this file. unlock.sh runs it after mounting, with the folders
# it just mounted as arguments (docs/encryption.md#if-it-breaks).
# A container that started while a folder was locked either sees it empty, or never started because Docker could not
# create its mount source. This restarts every container that bind-mounts
#   - one of the folders, or a folder inside one, or
#   - a folder above one, unless that bind follows the host's mounts (rslave or rshared),
# and starts the ones that failed to start. Other containers are not touched, and one you stopped stays stopped. With -n it only lists them (unlock.sh --status). With --stop (unlock.sh --lock) it stops the same containers and
# writes their names to ../.stopped-for-lock; the next unlock starts those, which it would otherwise leave stopped.
# Your own start commands go in a script beside this one.
set -uo pipefail

DRY=0
STOP=0
FAILED=0
if [ "${1:-}" = "-n" ]; then DRY=1; shift; fi
if [ "${1:-}" = "--stop" ]; then STOP=1; shift; fi
scripts_dir=$(dirname "$(dirname "$(readlink -f "$0")")")   # this script is in after-unlock.d
STOPPED_FILE="$scripts_dir/.stopped-for-lock"
command -v docker >/dev/null || exit 0   # encryption does not need Docker

# Names on standard input, one per line, come out in the order to start them. A container that joins another's network
# (network_mode: container:<name>) cannot start before that one runs, so it goes last.
start_order() {
  local name mode joiners=()
  while IFS= read -r name; do
    mode=$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$name" 2>/dev/null)
    case "$mode" in container:*) joiners+=("$name") ;; *) echo "$name" ;; esac
  done
  [ "${#joiners[@]}" = 0 ] || printf '%s\n' "${joiners[@]}"
}

names=$(docker ps -a --format '{{.Names}}' | start_order) || { echo "ERROR: cannot list containers. Is Docker running?" >&2; exit 1; }
for name in $names; do
  # Running, or a start that failed (state created, or exited by a restart policy after the error); anything else was stopped on purpose.
  state=$(docker inspect -f '{{.State.Status}}{{if .State.Error}} failed{{end}}' "$name") || { FAILED=1; continue; }
  case "$state" in running | restarting | 'created failed' | 'exited failed') ;; *) continue ;; esac

  hit=0
  # IFS=: keeps an empty propagation as an empty first field (counted as private); a colon in the path stays in source.
  while IFS=: read -r propagation source; do
    [ -n "$source" ] || continue   # docker inspect ends its output with an empty line, which would match everything
    # A bind that receives the host's mounts and unmounts as they happen (rslave or rshared, as Glances binds /mnt) loses
    # the folder at a lock and gains it at an unlock by itself. Any other bind above the folder keeps its own copy.
    follows=0
    case "$propagation" in rslave | rshared) follows=1 ;; esac
    for folder in "$@"; do
      case "$source/" in "$folder/"*) hit=1 ;; esac                         # the mount is the folder or inside it
      case "$folder/" in "$source/"*) [ "$follows" = 1 ] || hit=1 ;; esac   # the mount is above the folder
    done
  done < <(docker inspect -f '{{range .Mounts}}{{if eq .Type "bind"}}{{.Propagation}}:{{.Source}}{{"\n"}}{{end}}{{end}}' "$name")
  [ "$hit" = 1 ] || continue

  if [ "$DRY" = 1 ]; then
    echo "  $name ($state)"
  elif [ "$STOP" = 1 ]; then
    echo "Stopping $name"
    if docker stop "$name" >/dev/null; then echo "$name" >>"$STOPPED_FILE"; else echo "ERROR: could not stop $name." >&2; FAILED=1; fi
  else
    echo "Restarting $name"
    docker restart "$name" >/dev/null || { echo "ERROR: could not restart $name." >&2; FAILED=1; }
  fi
done
# The containers the last lock stopped are in state exited, so the loop above skips them: start them here, or list them with -n.
if [ -s "$STOPPED_FILE" ]; then
  if [ "$DRY" = 1 ]; then
    while IFS= read -r name; do echo "  $name (stopped by the lock)"; done <"$STOPPED_FILE"
  elif [ "$STOP" = 0 ]; then
    while IFS= read -r name; do
      echo "Starting $name"
      docker start "$name" >/dev/null || { echo "ERROR: could not start $name." >&2; FAILED=1; }
    done < <(start_order <"$STOPPED_FILE")
    rm -f "$STOPPED_FILE"
  fi
fi
exit "$FAILED"
