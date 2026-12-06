# Operate

Running set-up hosts; commands run from `ansible/`. Your own stacks: [extending.md](./extending.md). Problems:
[troubleshooting.md](./troubleshooting.md).

## Everyday commands

[`just`](https://just.systems) runs the recipes in the repo's `justfile`, from any folder in the repo; `just` alone lists them.

| Command | Does |
|---|---|
| `just deploy [tags] [flags]` | Syncs `config/` with the hosts, then runs `site.yml` |
| `just preview [tags] [flags]` | The same with `--check --diff`: shows what would change, changes nothing |
| `just settings [word]` | Every setting with its comment, default and your overrides |
| `just edit [vars\|vault] [--host H \| --all]` | Opens a vars or vault file in your editor, syncing `config/` around it |
| `just sync <command>` | [Secrets and syncing config](#secrets-and-syncing-config) |
| `just backups <host>` | Each backup job's last run and the next runs ([backups.md](./backups.md)) |
| `just disks <host>` | Each drive's recorded errors and the damaged files not yet repaired ([drives.md](./drives.md#corruption)) |
| `just unlock`, `lock`, `encryption-status <host>` | Encrypted folders ([encryption.md](./encryption.md)) |
| `just remove <host> <stack>` | [Stop a stack](#stop-a-stack) |
| `just os-upgrade [host]` | [Update the OS](#update-the-os-and-other-software) |
| `just setup <host>` | A host's first files and secrets ([setup.md](./setup.md#1-install-the-os-and-add-the-host)) |
| `just check` | Everything CI runs; run it before committing ([what it runs](#what-just-check-runs)) |
| `just deps` | Installs the Ansible collections and roles |
| `just platforms` | Checks every pinned image has arm64 and x64 builds (not part of `check`) |

```bash
just deploy immich,dozzle --limit pinas   # two stacks on one host
just deploy '' --limit pinas -K           # everything: '' means no tags, needed before flags; -K asks for sudo (first deploy only)
```

- **Tags:** a host role by name (`base`, `storage`, `pi`, `zram`, `tailscale`, `encryption`, `connectivity_watchdog`,
  `backup`), a stack by folder name, or `stacks` for all stacks. An unknown tag stops the command with the list. A tag
  only selects: a role that is off, or a stack not in `stacks`, still does nothing.
- **`--limit <host>`** runs on one host. The `config/` sync covers every host regardless.
- **A preview** does not start a stack new to the host, and can fail on a first deploy where a step needs a folder
  `--check` did not create.

## Settings

| File | Holds |
|---|---|
| `ansible/roles/<role>/defaults/main.yml` | Every setting, its default and a comment; a shipped stack's are its section of `roles/stacks/defaults/main.yml`. Not edited. |
| `config/group_vars/all/vars.yml` | Your values for every host |
| `config/host_vars/<host>/vars.yml` | One host's values: `stacks`, `drives`, switches |
| `config/group_vars/all/vault.yml`, `config/host_vars/<host>/vault.yml` | Secrets, encrypted |
| `config/inventory.yml` | The hosts and how to SSH in |
| `config/stacks/<name>/` | Your own stacks, and `compose.override.yml` files that change shipped ones ([extending.md](./extending.md)) |

A host's value beats the shared one, which beats the default. `just settings gitea` shows every setting with "gitea" in
its name, its comment and who overrides it. A `CAUTION:` in a comment says what changing the value later does.

Each deploy rewrites what Ansible put on a host (`/opt/services/<stack>/`, scripts, systemd units): change those in the
repo or `config/`.

## Secrets and syncing config

Secrets live in the `vault.yml` files, encrypted with the password in `config/.vault-pass`, which never goes to a host (the sync skips it) or
into git. Keep it in your password manager.

```bash
just edit vault --all          # shared secrets
just edit vault --host pinas   # one host's secrets
```

- A login is `vault_<service>_user` plus `vault_<service>_password`. Names are flat: Ansible replaces a dict, never merges it.
- A name in both vaults takes the host's value: move a key, do not copy it.

`just sync` keeps `config/` the same on every laptop through snapshots on the hosts (`~/.simple-nas/config/`, readable
only by the deploy user). Each host gets the shared files and its own vault, never another host's.

```bash
just sync push         # upload config/ to every host as a new snapshot
just sync pull         # take what changed on the hosts since your last sync
just sync diff         # files that differ from each host's latest snapshot
just sync list         # each host's snapshots
just sync wipe pinas   # delete the copies of config/ kept on one host
```

`just deploy` and `just edit` pull before and push after; `just preview` only pulls.

- **Conflict:** a file changed both here and on a host stops the command. `pull --force` takes the host's (yours goes to
  `config/.sync-backup/`); `push --force` uploads yours (the host's stays in an older snapshot).
- **A deleted file** is deleted on your other laptops at their next pull, unless one changed it; the deleted copy goes to
  `config/.sync-backup/`.
- `config/` can also be its own private git repository, for history and a copy off your laptops; the sync skips `.git/`
  and works the same. Vault files stay encrypted in git.

```bash
cd config && git init -b main                                  # from the repo root
cp ../config.example/.gitignore ../config.example/.gitattributes .   # leaves out .vault-pass and the sync's state
git config --global diff.ansible-vault.textconv "sh -c 'ansible-vault view --vault-password-file .vault-pass \"\$0\" 2>/dev/null || cat \"\$0\"'"
# ^ once per laptop: git diff and git log -p show vault changes decrypted (.gitattributes says why it is global)
git add -A && git commit -m config && git remote add origin <private repo URL> && git push -u origin main
```

<details>
<summary>Without <code>just edit</code>, and checking a vault is encrypted</summary>

`ansible-vault edit --vault-password-file config/.vault-pass <file>` (from the repo root) always works. An unencrypted vault still deploys, with its
secrets in plain text on your laptop: `head -1 <file>` must start with `$ANSIBLE_VAULT`.

</details>

## Alerts

A failed backup job, a backup that has not run for too long, the daily [disk check](./drives.md#corruption), the
[connectivity watchdog](./setup.md#connectivity-watchdog) coming back and a folder still locked after boot send an alert
to ntfy, and to the system log (`journalctl -t backup`, `-t drives`, `-t connectivity`, `-t unlock`). Nothing reports a host that is down.

**Run the ntfy server** on one host:

1. Add `ntfy` to its `stacks` (it needs Caddy and `caddy_private_domains`). `just setup` made its secrets:
   `vault_ntfy_user` and `vault_ntfy_password` in the host's vault, `vault_ntfy_token` in the shared one.
2. Set `ntfy_base_url` to the address your phone uses, such as `https://ntfy.pinas.example.com` (iPhone push is keyed by
   it), and `just deploy ntfy --limit pinas`.
3. In the ntfy app, add that server with the user and password, and subscribe to `ntfy_topic` (default `alerts`). The
   phone must be on Tailscale.

**Pick where alerts go.** `ntfy_destinations` names the destinations, usually in `config/group_vars/all/vars.yml` (a host's
own value replaces it whole). Each sender has one `<sender>_alert_to` naming one; `""`, the default, sends nothing.

```yaml
ntfy_destinations:
  home: {url: "https://ntfy.pinas.example.com/alerts", token: "{{ vault_ntfy_token }}"}   # this repo's ntfy
  public: {url: "{{ vault_ntfy_public_url }}"}                                            # ntfy.sh: no token
system_alert_to: home     # backup jobs, the disk check and the connectivity watchdog
unlock_alert_to: home     # a folder locked after boot
scrutiny_alert_to: home   # drive health
```

```bash
just deploy base,scrutiny                                         # base writes alert.sh; a stack with its own _alert_to reads it itself
/opt/services/scripts/alert.sh system test "test alert" "hello"   # on the host: sender, log tag, title, message
```

- Use `https://` or a tailnet address: the token travels in the request. A public topic works like a password: keep its
  address in the vault, with no `token`.
- After changing `vault_ntfy_token`, deploy `ntfy` too.

<details>
<summary>How it works, iPhone push</summary>

- `alert.sh` logs the message, then sends it if the sender names a destination. A send gives up after 15 seconds, so it
  cannot stall a backup. Tokens are files in `alert_token_dir`, which no backup copies.
- iPhone push for a self-hosted server goes through ntfy.sh, which sees a message ID and a hash of the topic.
  `ntfy_ios_push: false` stops that; the iPhone then shows messages only when the app refreshes.

</details>

## Update images

Each image is pinned in its stack's `compose.yml` (or `compose.yml.j2`). Read the release notes, change the tag, then:

```bash
just preview immich --limit pinas
just deploy immich --limit pinas
```

- A floating tag (`latest`) moves only when asked: `just deploy <stack> -e docker_pull_policy=always`. Then pin it:
  `docker inspect <container>` shows `org.opencontainers.image.version`.
- Immich updates can migrate its database: read its notes first. Its Postgres and Valkey are pinned by digest; change
  them only when Immich's notes say so.
- Stacks that build an image (backups, caddy, copyparty, unlock-page) rebuild on every deploy. Caddy's version is in its `Dockerfile`.

## Update the OS and other software

| What | How |
|---|---|
| OS packages: Docker Engine, Tailscale, restic, rclone, gocryptfs, kernel, Pi firmware | `just os-upgrade` (every host) or `just os-upgrade pinas`; add `-K` if asked. Deploys never upgrade them. |
| After a kernel or firmware upgrade | Reboot, [unlock](./encryption.md), recreate containers with a memory limit ([setup.md](./setup.md#memory-limits)) |
| zellij, resticprofile | The version in `roles/base/defaults/main.yml` or `roles/backup/defaults/main.yml`, then deploy `base` or `backup` |
| The laptop's tools | `just deps`; the linter versions are pinned at the top of the `justfile` |

A Docker Engine upgrade restarts the containers: upgrade at a quiet time.

## Stop a stack

```bash
# first take garage out of `stacks` in config/host_vars/pinas/vars.yml
just remove pinas garage   # compose down, delete /opt/services/garage and its database dump
```

Its data folders and named volumes stay. Their paths are the `*_DIR` lines of the stack's `.env`, which `remove` deletes:
note them first, and delete the folders yourself once sure. Take out its `cloudflared_ingress` rule too and run `just deploy cloudflared --limit <host>`, which deletes its DNS record.

## Switch a part off

Set the switch to `false` (or `encrypted_folders: []`) and deploy. The role removes the files it wrote, never data,
drives or packages.

| Switch | Off removes | Stays |
|---|---|---|
| `backup_local_enabled` and `backup_cloud_enabled` | the backup jobs and scripts | repositories, dumps, logs, password file |
| `encrypted_folders: []` | the unlock scripts and page socket | the encrypted data ([turning it off](./encryption.md#turning-it-off)) |
| `tailscale_enabled` | Tailscale's apt source | the package and its login |
| `pi_enabled: false`, `zram_enabled` | the memory cgroup arguments; the zram drop-in (both at the next boot) | |
| the other `*_enabled` switches | what each set up | |

`storage_enabled: false` skips the storage role and removes nothing.

## Rare commands

**Copy a folder and keep everything about its files** (moving data between drives). If it stops, run it again: it copies
only what is missing or changed.

```bash
sudo rsync -aHAX --progress /mnt/old/photos/ /mnt/new/photos/
# sudo         so it can keep owners
# -a           keep owner, permissions, dates and symbolic links
# -H -A -X     also keep hard links, access lists and extended attributes
# --progress   show each file as it copies
# trailing /   copy what is inside the folder (without it: /mnt/new/photos/photos)
# -n           dry run: copy nothing (add -v to list the files)
# --remove-source-files   delete each source file once copied (empty folders stay)
```

**SSH refuses a reinstalled host** because its key changed:

```bash
ssh-keygen -R pinas.example.ts.net   # -R: forget the saved key for this address (the ansible_host)
```

## What just check runs

`check` runs five private recipes in order; run one alone with e.g. `just _lint`.

- `_lint`: ansible-lint; shellcheck (warning and up) on `roles/*/files/*.sh`; ruff (rules `F` and `B`) on the `backups`,
  `dockge` and `unlock-page` stacks, `tools/` and `tests/`.
- `_syntax`: `site.yml` and `remove.yml` parse.
- `_vars` (`tools/check_vars.py`): no setting has a default in two roles; every `vault_*` name in use is in a
  `config.example` vault; every setting with no default is in a `config.example` vars file.
- `_links` (`tools/check_links.py`): every link to a heading in a doc names one that exists, and every `docs/<name>.md` a file.
- `_test`, into a temporary folder: `tests/render.yml` renders every template with the example values (an undefined
  variable or unknown `config/` key fails); the `tests/test_*.py` scripts; `tests/layouts.yml` (each drive layout);
  `tests/encryption.yml` (a wrong `encrypted_folders` entry fails); `tests/example.yml` (`config.example`'s stacks, checked
  by Compose, so it needs the Docker CLI); shellcheck on every rendered script.
