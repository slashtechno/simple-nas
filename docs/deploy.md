# Deploy

A deploy runs the Ansible playbook `ansible/site.yml` from the laptop and makes each host match `config/`. Settings: `just settings docker_`. Needs: a filled-in `config/` ([config.md](./config.md)) and SSH to the hosts.

## How it works

`just deploy` first syncs `config/` with the hosts ([config.md](./config.md#sync-config-between-laptops)), then runs the playbook on every host in the inventory: the host roles, then the stacks ([the order](./overview.md#the-order-of-a-deploy)).

A deploy changes only what differs. A second run with no change in between reports nothing changed.

Each deploy rewrites what Ansible put on a host: `/opt/services/<stack>/`, the scripts and the systemd units. Change those in the repo or in `config/`, never on the host. A deploy never upgrades OS packages and never moves a pinned image.

A tag narrows a deploy to some roles or stacks, and `--limit` to some hosts. Both only select: a role that is switched off, or a stack that is not in the host's `stacks`, still does nothing.

## Run a command

[`just`](https://just.systems) runs the recipes in the repo's `justfile` from any folder in the repo; `just` alone lists them. Without it installed, `uvx --from rust-just just <recipe>` runs one.

| Command | Does |
|---|---|
| `just deploy [tags] [flags]` | Syncs `config/`, then runs the playbook |
| `just preview [tags] [flags]` | The same with `--check --diff`: shows what would change, changes nothing |
| `just settings [word]` | Every setting with its comment, default and your overrides ([config.md](./config.md#find-or-change-a-setting)) |
| `just edit [vars\|vault] [--host H \| --all]` | Opens a vars or vault file in your editor ([config.md](./config.md#edit-a-secret)) |
| `just sync <command>` | Copies `config/` between laptops ([config.md](./config.md#sync-config-between-laptops)) |
| `just setup <host>` | A host's first files and secrets ([setup.md](./setup.md#3-clone-the-repo-and-create-config)) |
| `just backups <host>` | Each backup job's last run and result, and the next runs ([backups.md](./backups.md)) |
| `just disks <host>` | Each drive's recorded errors and the damaged files not yet repaired ([drive-health.md](./drive-health.md)) |
| `just unlock <host>`, `just lock <host>`, `just encryption-status <host>` | Encrypted folders ([encryption.md](./encryption.md)) |
| `just os-upgrade [host] [flags]` | [Upgrade the OS](#upgrade-the-os) |
| `just deps` | Installs the Ansible collections and roles from `ansible/requirements.yml` |
| `just check` | [Everything CI runs](#check-the-repo-before-committing) |
| `just platforms` | Checks every pinned image has arm64 and x64 builds; run it after a version change (needs Docker and the network) |

## Deploy part of the system

```bash
just deploy                               # every role and stack, on every host
just deploy immich,dozzle --limit pinas   # two stacks, on one host
just deploy '' --limit pinas              # everything on one host
```

- **Tags** are the first argument, separated by commas: a host role by name (`storage`, `base`, `pi`, `zram`, `tailscale`, `encryption`, `connectivity_watchdog`, `backup`), a stack by its folder name, or `stacks` for all stacks.
- **Flags** come after the tags and go to `ansible-playbook` as they are. `--limit <host>` runs on one host (`--limit pinas,pi4` on two). `-K` asks for the sudo password, which only a host's first deploy needs. `-e name=value` sets a setting for this run only.
- **`''`** is an empty tag list. The first argument is always the tags, so a deploy of everything with flags needs it as a placeholder.

## Preview a deploy

```bash
just preview immich --limit pinas   # the same arguments as deploy
```

A preview shows each file's changes as a diff, except a stack's `.env`, which may hold secrets. Two limits:

- It does not start a stack that is new to the host, so nothing after the stack's files is shown.
- On a host's first deploy it can fail where a step needs a folder or package that only a real run creates.

## Recreate containers

A container keeps the limits and mounts it was created with. After a change outside its Compose file, a deploy sees nothing to do, so tell it to recreate:

```bash
just deploy '' --limit pinas -e docker_recreate=always   # -e: for this run only; recreate every container, changed or not
```

Use it once after each of these, following the reboot and the [unlock](./encryption.md) where they apply:

- a Raspberry Pi's first reboot after its first deploy: a container created while the memory cgroup was off stored no memory limit ([host.md](./host.md));
- a kernel or firmware upgrade;
- moving data to another drive, or changing where a drive is mounted ([drives.md](./drives.md)).

Name a stack in place of `''` to recreate only that one.

## Update an image

Each image version is pinned in its stack's `compose.yml` or `compose.yml.j2`. Read the app's release notes and its [stack notes](../ansible/stacks/README.md), change the tag, then:

```bash
just preview immich --limit pinas
just deploy immich --limit pinas
```

A floating tag such as `latest` moves only when asked:

```bash
just deploy <stack> -e docker_pull_policy=always                                                # pull even when the host has an image with this tag
docker inspect <container> --format '{{ index .Config.Labels "org.opencontainers.image.version" }}'   # on the host: the version it got, to pin
```

The stacks that build their image on the host (backups, caddy, copyparty, unlock-page) rebuild on every deploy.

## Upgrade the OS

```bash
just os-upgrade         # apt's safe upgrade on every host
just os-upgrade pinas   # on one host; add -K if it asks for the sudo password
```

Only this command upgrades OS packages: Docker Engine, Tailscale, restic, rclone, gocryptfs, the kernel and Pi firmware. A Docker Engine upgrade restarts the containers, so pick a quiet time. After a kernel or firmware upgrade, reboot, unlock, and see [Recreate containers](#recreate-containers).

Two tools are pinned in role defaults instead: `zellij_version` (deploy `base`) and `resticprofile_version` (deploy `backup`). On the laptop, `just deps` updates the Ansible collections, and the linter versions are pinned at the top of the `justfile`.

## Switch a part off

**A host role:** set its switch to `false` ([the switches](./overview.md#the-parts)) and deploy. The role removes the files it wrote, and never data, drives or packages. A host where the part never ran shows no change.

| Switch | Off removes | Stays | Then |
|---|---|---|---|
| `backup_local_enabled` and `backup_cloud_enabled`, both off | the backup jobs and scripts | repositories, dumps, logs, the password file | |
| `encrypted_folders: []` | the unlock scripts and the unlock page's socket | the encrypted data | Decrypt each folder with its script first: [encryption.md](./encryption.md) |
| `tailscale_enabled` | Tailscale's apt source and key | the package, its login and the connection | |
| `pi_enabled: false` | the memory cgroup arguments | | Reboot |
| `zram_enabled` | the zram size drop-ins | | Reboot |
| `storage_enabled` | nothing: the role is skipped | every fstab line and mount | [drives.md](./drives.md) |
| the other `*_enabled` switches | what each set up | | |

**A stack:** take it out of the host's `stacks` and deploy everything, or only the stacks:

```bash
just deploy stacks --limit pinas   # removes the stacks taken out of `stacks`, deploys the rest
```

- The deploy stops the stack's containers, deletes `/opt/services/<stack>` and removes its dump script.
- Its data folders, its named volumes and the dumps already written stay. The data paths are the `*_DIR` lines of the stack's `.env`, which goes with the folder: note them first, and delete the data yourself once you are sure.
- A deploy of other tags (`just deploy immich`) removes nothing. A preview shows the removal.
- Stacks made in Dockge are never removed.

Three stacks keep something outside their folder:

| Stack | Also removed | Stays |
|---|---|---|
| `caddy` | this host's DNS records for its private domains | certificates in `caddy_data_dir` |
| `cloudflared` | the tunnel's rules and its DNS records | the empty tunnel, in the Cloudflare dashboard until you delete it there |
| `unlock-page` | its socket on the host, by the `encryption` role | |

The unlock page's socket goes only when the `encryption` role runs, so remove that stack with a full deploy. A stack with a public hostname also has a rule in `cloudflared_ingress`: take the rule out in the same change, and the full deploy deletes its DNS record ([web-access.md](./web-access.md)).

## Retire a host

1. Set `stacks: []` in the host's `vars.yml` and deploy. Every stack is removed, with Caddy's and the tunnel's DNS records.

   ```bash
   just deploy '' --limit pi4
   ```

2. Delete the copies of `config/` the host keeps:

   ```bash
   just sync wipe pi4
   ```

3. Take the host out of `config/inventory.yml`, delete `config/host_vars/pi4/`, and remove the machine in the Tailscale admin console.

The data on its drives is untouched. Moving its data to a new host first: [recover.md](./recover.md).

## Deploy from CI

A CI job needs the vault password, `config/`, an SSH key the hosts accept and a way onto the tailnet. A GitHub Actions job, with each of those as a CI secret:

```yaml
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: tailscale/github-action@v3          # joins the tailnet with an OAuth client
        with:
          oauth-client-id: ${{ secrets.TS_OAUTH_CLIENT_ID }}
          oauth-secret: ${{ secrets.TS_OAUTH_SECRET }}
          tags: tag:ci
      - uses: astral-sh/setup-uv@v5
      - uses: extractions/setup-just@v2
      - run: uv tool install "ansible>=14,<15" && just deps
      - run: |
          install -D -m 600 /dev/stdin config/.vault-pass <<< "${{ secrets.VAULT_PASS }}"   # -D: create config/ too; -m 600: only the job's user reads it
          install -m 600 /dev/stdin config/inventory.yml <<< "${{ secrets.INVENTORY }}"
          install -m 700 -d ~/.ssh && install -m 600 /dev/stdin ~/.ssh/id_ed25519 <<< "${{ secrets.SSH_KEY }}"
      - run: just deploy
```

- `just deploy` pulls the rest of `config/` from the hosts: with no earlier sync to compare against, it takes each host's newest snapshot.
- With `config/` in git ([config.md](./config.md#keep-config-in-git)), check that repository out into `config/` in place of the `INVENTORY` line.
- Either way, a file that differs from a host's snapshot stops the job as a sync conflict: the `INVENTORY` secret, or the config repository, must match what a laptop last pushed with `just sync push`.
- Give the CI key and the Tailscale tag only the access a deploy needs.

## Check the repo before committing

```bash
just check   # everything CI runs on a push; needs the Docker CLI
```

It runs five private recipes in order; run one alone with `just _lint`. The exact commands are in the `justfile`.

- `_lint`: ansible-lint, shellcheck on the roles' scripts, ruff on the Python.
- `_syntax`: `site.yml` parses.
- `_vars`: no setting has a default in two roles; every vault name in use, and every setting with no default, is in `config.example/`.
- `_links`: every link to a doc heading names one that exists.
- `_test`: renders every template with example values and `config.example/` itself, runs the scripts in `ansible/tests/`, and runs shellcheck on every rendered script.

## If it breaks

Read the last red message first: the checks name the setting or file to fix.

### `No tag '<name>' in site.yml`

The tag matches no role and no stack in any host's `stacks`; the message lists the valid ones. With `No tag '--limit'`, a flag stood where the tags go: pass `''` first ([Deploy part of the system](#deploy-part-of-the-system)). The recipe checks tags because Ansible runs nothing for an unknown tag and reports success.

### `Missing sudo password`

The host has no passwordless sudo yet. Add `-K` for this run; the `base` role installs it.

### A task fails on `password_hash`

Ansible's Python lacks the hashing library. Install it there:

```bash
pip install passlib bcrypt   # in the Python environment Ansible runs from
```

### A setting is missing or wrong

The message names the setting. `just settings <word>` shows its comment, its default and your value.

### `sync: ...` stops the deploy

The config sync found a conflict: [config.md](./config.md#if-it-breaks).

### `` `tailscale ip -4` did not print one address ``

Caddy needs the host's tailnet address, and the host has not run `sudo tailscale up`: [setup.md](./setup.md#5-prepare-the-host).

### A stack fails on a locked folder

An encrypted folder it uses is locked: [encryption.md](./encryption.md).

### SSH refuses a reinstalled host

Its host key changed: [network.md](./network.md).

