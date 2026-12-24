# Common commands. Run `just` to list them. Install: brew install just
# (or run any recipe without installing: uvx --from rust-just just <recipe>)

# Every recipe runs in ansible/, where ansible.cfg and the playbooks are; run `just` from anywhere in the repo.
set working-directory := 'ansible'

# Lint tool versions. A new release can fail `just check` with no change in this repo, so they are pinned; raise them on purpose.
ansible_lint := "ansible-lint==26.10.1"
shellcheck := "shellcheck-py==0.11.0.1"
ruff := "ruff==0.17.3"

# Where the hosts keep their scripts: the default of scripts_dir. Change it here too if you set scripts_dir or stacks_dir.
scripts_dir := "/opt/stacks/scripts"

# bash, so the recipes that pass your flags on can keep their quoting ("${@:2}").
set shell := ["bash", "-uc"]

[private]
default:
    @just --list

# List every setting with its default, file and overrides; a word filters by name: `just settings gitea`
settings word='':
    @if command -v uv >/dev/null; then uv run --quiet tools/settings.py "{{ word }}"; else python3 tools/settings.py "{{ word }}"; fi

# Install the Ansible collections and roles this repo needs
deps:
    ansible-galaxy collection install -r requirements.yml
    ansible-galaxy role install -r requirements.yml

# (Steps of `check`; private, run one with e.g. `just _lint`.)
# Style and bug checks: ansible-lint, shellcheck on shipped scripts, ruff on the shipped Python
_lint:
    uvx {{ ansible_lint }}
    find roles stacks -name '*.sh' -print0 | xargs -0 uvx --from {{ shellcheck }} shellcheck --severity=warning
    uvx {{ ruff }} check --isolated --select F,B stacks roles tools tests filter_plugins

# The playbooks parse
_syntax:
    ansible-playbook --syntax-check site.yml check-config.yml facts.yml

# Render every template and stack with the example vars and check the output, run every tests/test_*.py (the scripts'
# behaviour tests; each gets the rendered folder), the drive layouts, the settings checks' good and bad cases and the
# example config with its example stack, then shellcheck and ruff the rendered scripts
_test:
    #!/usr/bin/env bash
    set -euo pipefail
    out="$(mktemp -d)"
    ansible-playbook -i tests/inventory.yml tests/render.yml -e "out_dir=$out"
    for t in tests/test_*.py; do python3 -I "$t" "$out"; done
    ansible-playbook -i tests/inventory.yml tests/layouts.yml -e "out_dir=$out"
    ansible-playbook -i tests/inventory.yml tests/copyparty.yml
    ansible-playbook -i tests/inventory.yml tests/encryption.yml
    ansible-playbook -i tests/inventory.yml tests/access.yml
    ansible-playbook -i ../config.example/inventory.yml check-config.yml --skip-tags example_secrets \
      -e '{"stacks": [caddy, tinyauth, ntfy, dozzle, example, homepage], "stacks_owner_dir": "'"$PWD"'/../config.example/stacks"}'
    find "$out" -name '*.sh' -print0 | xargs -0 uvx --from {{ shellcheck }} shellcheck --severity=warning
    uvx {{ ruff }} check --isolated --select F,B "$out"
    echo "Rendered templates are in $out"

# Fail if a setting has a default in two roles, or a vault name or a setting with no default is missing from config.example
_vars:
    python3 tools/check_vars.py

# Fail if a `file.md#anchor` reference names a heading that does not exist
_links:
    python3 tools/check_links.py

# Check that every image the stacks pin has arm64 and x64 builds (needs docker and network; not part of `check`)
platforms:
    python3 tools/check_platforms.py

# Everything CI runs. Run this before committing.
check: _lint _syntax _vars _links _test

# Deploy everything or one stack or role: `just deploy immich`, `just deploy '' --limit pinas`
[positional-arguments]
deploy tags='' *flags: (_tags tags)
    ansible-playbook site.yml --vault-password-file ../config/.vault-pass {{ if tags == '' { '' } else { '--tags ' + tags } }} "${@:2}"

# Stops a deploy or preview whose tag matches no role: ansible runs nothing for an unknown tag and exits 0.
_tags tags:
    #!/usr/bin/env bash
    set -euo pipefail
    [ -n "{{ tags }}" ] || exit 0
    case "{{ tags }}" in -*) echo "Flags go after the tags; for every role and stack pass '' first: just deploy '' {{ tags }}" >&2; exit 1;; esac
    known=$(ansible-playbook site.yml --list-tags | sed -n 's/.*TASK TAGS: \[\(.*\)\]/\1/p' | tr -d ',')
    [ -n "$known" ] || { echo "Could not read the tags from 'ansible-playbook --list-tags' (its output format changed?)." >&2; exit 1; }
    # A looped include shows only `always` here: a stack's tag is its name, valid when some host lists it in `stacks`.
    known="$known stacks $(ansible-inventory --list --vault-password-file ../config/.vault-pass \
      | python3 -c 'import json, sys; print(*sorted({s for v in json.load(sys.stdin)["_meta"]["hostvars"].values() for s in v.get("stacks", [])}))')"
    for tag in $(echo "{{ tags }}" | tr ',' ' '); do
      echo "$known" | tr ' ' '\n' | grep -qx -- "$tag" || { echo "No tag '$tag' in site.yml. Tags: $known" >&2; exit 1; }
    done

# apt upgrade on every server, or one: `just os-upgrade pinas`. Reboot afterwards if the kernel or firmware changed.
[positional-arguments]
os-upgrade limit='servers' *flags:
    ansible {{ limit }} --vault-password-file ../config/.vault-pass --become -m ansible.builtin.apt -a "update_cache=yes upgrade=safe" "${@:2}"

# Check config/ without reaching a host: the checks a deploy starts with, and Compose reads every stack. One host: `just check-config --limit pinas`
[positional-arguments]
check-config *flags:
    @ANSIBLE_DISPLAY_OK_HOSTS=false ANSIBLE_DISPLAY_SKIPPED_HOSTS=false \
      ansible-playbook check-config.yml --vault-password-file ../config/.vault-pass "$@" && echo "No problem found."

# What the deploy found in an app's Compose files: web names and who may open them, ports, data folders, the names in its .env.
# Reaches no host and prints no secret: `just facts dozzle`, or `just facts '' --limit pinas` for every app of a host
[positional-arguments]
facts stack='' *flags:
    @ANSIBLE_DISPLAY_OK_HOSTS=false ANSIBLE_DISPLAY_SKIPPED_HOSTS=false \
      ansible-playbook facts.yml --vault-password-file ../config/.vault-pass -e only={{ quote(stack) }} "${@:2}"

# First-run setup for a host: config/.vault-pass, config/host_vars/<host>/vars.yml, random vault secrets. Safe to rerun.
setup host:
    python3 tools/setup.py {{ host }}

# Open a vars or vault file in an editor (needs uv): `just edit vault --host pinas`
[positional-arguments]
edit *args:
    uv run --quiet tools/edit.py "$@"

# Show what a deploy would change on the hosts, changing nothing there. Same arguments as deploy.
[positional-arguments]
preview tags='' *flags: (_tags tags)
    ansible-playbook site.yml --check --diff --vault-password-file ../config/.vault-pass {{ if tags == '' { '' } else { '--tags ' + tags } }} "${@:2}"

# Unlock a host's encrypted folders over SSH; it asks for the passphrase here: `just unlock pinas` (docs/encryption.md)
unlock host:
    target="$(just _ssh_target {{ host }})" && ssh -t "$target" sudo {{ scripts_dir }}/unlock.sh

# Lock a host's encrypted folders, stopping the containers that use them; `just unlock` reverses it: `just lock pinas`
lock host:
    target="$(just _ssh_target {{ host }})" && ssh -t "$target" sudo {{ scripts_dir }}/unlock.sh --lock

# Each backup job's last run and result, then when the backups run next: `just backups pinas` (docs/backups.md)
backups host:
    target="$(just _ssh_target {{ host }})" && ssh "$target" 'sudo {{ scripts_dir }}/backup-stale.py --status; systemctl list-timers "backup-*" --no-pager'

# Each drive's errors, the damaged files the daily check could not repair, what the check reported and repaired this week,
# and the last and next run of that check, the btrfs scrub and the defragment; repairs nothing
disks host:
    target="$(just _ssh_target {{ host }})" && ssh "$target" 'sudo {{ scripts_dir }}/disk-check.sh --status; echo; journalctl -t drives --since -7d --no-pager -q -o short; systemctl list-timers disk-check.timer "btrfs-scrub*" "btrfs-defrag*" --no-pager --no-legend'

# Show which encrypted folders are locked and which containers wait for them: `just encryption-status pinas`
encryption-status host:
    target="$(just _ssh_target {{ host }})" && ssh "$target" sudo {{ scripts_dir }}/unlock.sh --status

# Open an app past Caddy and the login, at http://localhost:<port> until Ctrl-C: `just tunnel pi dozzle 8080` (the container's
# name, and the port its caddy.reverse_proxy label names; docs/web-access.md#reach-an-app-without-caddy-or-the-login)
tunnel host container port:
    #!/usr/bin/env bash
    set -euo pipefail
    target="$(just _ssh_target {{ host }})"
    address="$(ssh "$target" "docker inspect -f '{{{{range .NetworkSettings.Networks}}{{{{.IPAddress}} {{{{end}}' {{ container }}" | awk '{print $1}')"
    [ -n "$address" ] || { echo "{{ container }} has no address here: it is not running, or it uses the host's network." >&2; exit 1; }
    echo "Open http://localhost:{{ port }} (Ctrl-C closes it)"
    ssh -N -L "{{ port }}:$address:{{ port }}" "$target"   # -N: no shell; -L: this port here goes to that address from the host

# Prints user@address for a host, from the inventory (the same ones `deploy` uses).
_ssh_target host:
    @ansible-inventory --host {{ host }} --vault-password-file ../config/.vault-pass | python3 -c 'import json, sys; h = json.loads(sys.stdin.read() or "{}"); sys.exit("ansible-inventory gave no host {{ host }} (its error, if any, is above).") if not h else print((h["ansible_user"] + "@" if "ansible_user" in h else "") + h.get("ansible_host", "{{ host }}"))'
