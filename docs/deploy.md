# Deploy

A deploy makes each host match `config/`. Settings: `just settings docker_`. Needs: a filled-in `config/` ([config.md](./config.md)) and SSH to the hosts.

## How it works

`just deploy` runs the playbook `ansible/site.yml` on every host in the inventory: the host roles, then the stacks. It changes only what differs.

Each deploy rewrites what Ansible put on a host: `/opt/stacks/<stack>/`, the scripts and the systemd units. Change those in the repo or in `config/`, never on the host.

A tag narrows a deploy to some roles or stacks, and `--limit` to some hosts. Both only select: a role switched off, or a stack not in the host's `stacks`, still does nothing.

## List the commands

```bash
just --list   # every command with its description
```

[`just`](https://just.systems) runs the recipes in the repo's `justfile` from any folder in the repo; without it installed, `uvx --from rust-just just <recipe>` runs one. Each part's page explains its own commands. `just check` runs what CI runs ([extending.md](./extending.md#check-a-change)).

## Deploy part of the system

```bash
just deploy                               # every role and stack, on every host
just deploy immich,dozzle --limit pinas   # two stacks, on one host
just deploy '' --limit pinas              # everything on one host
```

- **Tags** are the first argument, separated by commas: a host role by name ([the list](./overview.md#the-order-of-a-deploy)), a stack by its folder name, or `stacks` for all stacks.
- **Flags** come after the tags and go to `ansible-playbook` as they are. `--limit <host>` runs on one host (`--limit pinas,otherhost` on two). `-K` asks for the sudo password, which only a host's first deploy needs. `-e name=value` sets a setting for this run only.
- **`''`** is an empty tag list: the first argument is always the tags, so a deploy of everything with flags needs the placeholder.

Without `just`, the same in Ansible's own words, in `ansible/`, whose `ansible.cfg` names the inventory and the vault password:

```bash
ansible-playbook site.yml --tags immich --limit pinas                  # just deploy immich --limit pinas
ansible-playbook site.yml --tags immich --limit pinas --check --diff   # just preview immich --limit pinas
```

## Preview a deploy

```bash
just preview immich --limit pinas   # the same arguments as deploy
```

A preview runs the playbook with `--check --diff`: it shows each file's changes and changes nothing. A stack's `.env` is not shown, since it may hold secrets. Two limits:

- It does not start a stack new to the host, so nothing after the stack's files is shown.
- On a host's first deploy it can fail where a step needs a folder or package that only a real run creates.

## Recreate containers

A container keeps the limits and mounts it was created with. After a change outside its Compose file, a deploy sees nothing to do, so tell it to recreate:

```bash
just deploy '' --limit pinas -e docker_recreate=always   # -e: for this run only; recreate every container, changed or not
```

Use it once, following the reboot and the [unlock](./encryption.md) where they apply, after a Raspberry Pi's first reboot (containers created while the memory cgroup was off stored no memory limit: [host.md](./host.md)), a kernel or firmware upgrade, or a move of data or of a drive's mount ([drives.md](./drives.md)). Name a stack in place of `''` to recreate only that one.

## Update an image

A deploy never moves a version by itself, and nothing announces a new one: watch the app's releases. Each version is pinned in its stack's `compose.yml` or `compose.yml.j2`, as an `image:` tag or, for an image built on the host, a build argument.

1. Read the release notes of every version you skip, and the app's [stack notes](../ansible/stacks/README.md).
2. Before a major version, back up on the host. An app may convert its data on the first start, and the old version then cannot read it.

   ```bash
   sudo systemctl start backup-local   # dumps each app's database, then backs up; returns when done
   ```

3. Change the version, then:

   ```bash
   just preview immich --limit pinas
   just deploy immich --limit pinas
   ```

An image with no build for the host's processor stops the deploy at the pull, with the old containers still running. To go back, put the old version back and deploy. If the app converted its data, also [restore its database](./recover.md#2-restore-an-apps-database) from before the update.

A floating tag such as `latest` moves only when asked:

```bash
just deploy <stack> -e docker_pull_policy=always   # pull even when the host has an image with this tag
```

The stacks that build their image on the host (caddy, copyparty, unlock-page) rebuild on every deploy.

## Upgrade the OS

```bash
just os-upgrade         # apt's safe upgrade on every host
just os-upgrade pinas   # on one host; add -K if it asks for the sudo password
```

Only this command upgrades OS packages (Docker Engine, Tailscale, restic, rclone, gocryptfs, the kernel, Pi firmware); a deploy never does, and never moves a pinned image. A Docker Engine upgrade restarts the containers, so pick a quiet time. After a kernel or firmware upgrade, reboot, unlock, and [recreate the containers](#recreate-containers). After a restic upgrade, deploy `backup`: with `backup_read_all_files_enabled` the backup runs its own copy of restic, which that deploy replaces.

Two tools are pinned in role defaults instead: `zellij_version` (deploy `base`) and `resticprofile_version` (deploy `backup`). On the laptop, `just deps` updates the Ansible collections.

## Switch a part off

**A host role:** set its switch to `false` ([the switches](./overview.md#the-parts)) and deploy. The role removes the files it wrote, never data, drives or packages. A host where the part never ran shows no change.

| Switch | Off removes | Stays | Then |
|---|---|---|---|
| `backup_local_enabled` and `backup_cloud_enabled`, both off | the backup jobs and scripts | repositories, dumps, logs, the password file, the rclone login | |
| `encrypted_folders: []` | the unlock scripts and the unlock page's socket | the encrypted data | Decrypt each folder with its script first: [encryption.md](./encryption.md) |
| `tailscale_enabled` | Tailscale's apt source and key, the forwarding file for an exit node or routes | the package, its login and the connection | |
| `pi_enabled: false` | the memory cgroup arguments | | Reboot |
| `zram_enabled` | the zram size drop-ins | | Reboot |
| `storage_enabled` | nothing: the role is skipped | every fstab line and mount | [drives.md](./drives.md) |
| the other `*_enabled` switches | what each set up | | |

**A stack:** take it out of the host's `stacks` and deploy everything, or only the stacks:

```bash
just deploy stacks --limit pinas   # removes the stacks taken out of `stacks`, deploys the rest
```

- The deploy stops the stack's containers, deletes `/opt/stacks/<stack>` and removes its dump script.
- Its data folders, named volumes and the dumps already written stay. The data paths are the `*_DIR` lines of the stack's `.env`, which goes with the folder: note them first, and delete the data yourself once you are sure.
- A deploy of other tags (`just deploy immich`) removes nothing. A preview shows the removal.
- Stacks made in Dockge are never removed, nor is any folder in `/opt/stacks` without the `.deployed-by-ansible` file a deploy writes once a stack's compose file is in place: a Compose project you keep there yourself stays.

Two stacks keep something outside their folder, which their `remove.yml` cleans up:

| Stack | Also removed | Stays |
|---|---|---|
| `caddy` | this host's DNS records for its private domains | certificates in `caddy_data_dir` |
| `cloudflared` | the tunnel's rules and its DNS records | the empty tunnel, in the Cloudflare dashboard until you delete it there |

Before taking out `tinyauth`, remove `caddy.import: tinyauth_forwarder` from containers the deploy does not run (stacks made in Dockge): Caddy refuses its whole config while a site imports a snippet that is gone. The unlock page's socket on the host is removed by the `encryption` role, so remove that stack with a full deploy. A stack with a public hostname also has a rule in `cloudflared_ingress`: take the rule out in the same change; its DNS record stays ([web-access.md](./web-access.md#limits)).

## Retire a host

1. Set `stacks: []` in the host's `vars.yml`, then:

   ```bash
   just deploy '' --limit pinas   # removes every stack, with Caddy's and the tunnel's DNS records
   ```

2. Take the host out of `config/inventory.yml`, delete `config/host_vars/pinas/`, and, on a tailnet, remove the machine in the Tailscale admin console.

The data on its drives is untouched. To move it to a new host first: [recover.md](./recover.md).

## Deploy from CI

No workflow ships. A CI job needs four things, each from a CI secret: a way to reach the hosts (on a tailnet, Tailscale's GitHub Action with an OAuth client), an SSH key the hosts accept, the vault password in `config/.vault-pass`, and `config/` checked out from [its git repository](./config.md#keep-config-in-git). It installs `ansible`, `just` and `uv`, then runs:

```bash
just deps     # the Ansible collections and roles
just deploy
```

Give the CI key and the Tailscale client only the access a deploy needs.

## If it breaks

Read the last red message first: the checks name the setting or file to fix.

### `No tag '<name>' in site.yml`

The tag matches no role and no stack in any host's `stacks`; the message lists the valid ones.

### `argument -t/--tags: expected one argument`

A flag stands where the tags go. Pass `''` first (`just deploy '' --limit pinas`).

### `Missing sudo password`

The host has no passwordless sudo yet. Add `-K` for this run; the `base` role installs it.

### A task fails on `password_hash`

Ansible's Python lacks the hashing library. Install it there:

```bash
ansible --version                                  # the "python version" line ends with the path of Ansible's Python
<that path> -m pip install passlib bcrypt          # with uv: uv tool install ansible --with passlib --with bcrypt ... (setup.md)
```
