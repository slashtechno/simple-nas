# Deploy

How to apply your changes to the servers, update apps, and switch things off. The usual steps for a change, and how to undo one, are in [everyday-use.md](./everyday-use.md#make-a-change). Settings: `just settings docker_`. Needs: a filled-in [`config/`](./config.md) and SSH to the servers.

## How it works

You edit files on your laptop, and `just deploy` makes the servers match them. It changes only what is different. [changing-the-code.md](./changing-the-code.md) follows one deploy step by step.

```mermaid
flowchart LR
  edit["Edit config/ or an app"] --> check["just check-config<br/>finds mistakes on the laptop"]
  check --> preview["just preview<br/>shows what would change"]
  preview --> deploy["just deploy<br/>changes the server"]
```

A deploy writes its files again each time: the app folders in `/opt/stacks`, the scripts and the systemd units. If you edit one of them on the server, your edit works until the next deploy of that part. To keep an edit, [copy it back to the laptop](#try-a-change-on-the-server).

`just --list` shows every command. You can run them from any folder in the repo.

## Deploy part of the system

```bash
just deploy                               # everything, on every server
just deploy immich,dozzle --limit pinas   # two apps, on one server
just deploy '' --limit pinas              # everything, on one server
```

The first argument says what to deploy, separated by commas. It can be an app's folder name, `stacks` for all the apps, or a part of the server: `storage`, `base`, `pi`, `zram`, `tailscale`, `encryption`, `connectivity_watchdog` or `backup`. If you want everything but also need a flag, write `''` first, as in the last line.

Everything after that goes to Ansible as it is:

- `--limit pinas` deploys to one server, and `--limit pinas,otherhost` to two.
- `-K` asks for your sudo password, which only a server's first deploy needs.
- `-e name=value` changes a setting for this run only.

The same in Ansible's own commands, in the `ansible/` folder:

```bash
ansible-playbook site.yml --tags immich --limit pinas                  # just deploy immich --limit pinas
ansible-playbook site.yml --tags immich --limit pinas --check --diff   # just preview immich --limit pinas
```

## Preview a deploy

```bash
just preview immich --limit pinas   # takes the same arguments as deploy
```

A preview shows the lines that would change in each file on the server, but changes nothing. For a file with secrets, such as an app's `.env`, it only says that the file would change.

If an app is new to the server, the preview shows its files and nothing after that. On a new server, a preview can fail because it needs something that only a real deploy installs.

To look for mistakes in `config/` and your own apps without connecting to a server:

```bash
just check-config                 # for every server
just check-config --limit pinas   # for one
```

It runs the checks that a deploy makes on the laptop. What only shows on the server itself needs a preview.

## Try a change on the server

Each app on the server is an ordinary Compose project in `/opt/stacks/<app>`, with the same `compose.yml` as in the repo. You can try something there first:

```bash
ssh <user>@<server's address>
cd /opt/stacks/dozzle
nano compose.yml
docker compose up -d      # apply it; docker compose logs -f shows how it goes
```

After a change to a config file in the folder, run `docker compose restart` instead.

To keep the change, copy the file back to the repo on your laptop. For an app of your own, copy it to `config/stacks/<app>/` instead.

```bash
scp <user>@<server's address>:/opt/stacks/dozzle/compose.yml ansible/stacks/dozzle/compose.yml
git diff                              # should show your change and nothing else
just preview dozzle --limit pinas     # should show no change to compose.yml
git commit -am "Dozzle: ..."
```

Every server that runs Dozzle uses that file. For a change to one server only, see [apps.md](./apps.md#change-a-shipped-stack).

To undo the change, run `just deploy dozzle --limit pinas`. Don't edit `.env` or `compose.lists.yml` this way: the deploy makes them from your vault and `vars.yml`, so change those.

## Recreate containers

A container keeps the memory limits and folders it was created with. If you change something outside the Compose file, the deploy doesn't notice, and you have to tell it to recreate the containers:

```bash
just deploy '' --limit pinas -e docker_recreate=always   # an app's name in place of '' recreates only that app
```

You need this in two cases:

- After you moved data, or changed where a drive is mounted ([drives.md](./drives.md)).
- On a Raspberry Pi, after its first reboot and after a firmware upgrade, so that [memory limits](./host.md#enforce-memory-limits-on-a-raspberry-pi) apply.

If the server has encrypted folders, [unlock](./encryption.md#unlock-after-a-boot) them first.

## Update an image

An app stays at the version in its `compose.yml` until you change it. Nothing tells you about new versions, so follow the app's releases.

1. Read the release notes of the new version and of every version you skip, and the app's [notes](../ansible/stacks/README.md).
2. Before a major version, run a backup on the server. The new version may convert its data so that the old one can't read it.

   ```bash
   sudo systemctl start backup-local   # dumps the databases, then backs up; returns when it is done
   ```

3. Change the version in `compose.yml`, on every line that has it (Immich has two). Then:

   ```bash
   just preview immich --limit pinas
   just deploy immich --limit pinas
   ```

If the new image doesn't exist for your server's processor, the deploy stops and the old containers keep running.

To go back, write the old version again and deploy. This doesn't bring back the data. If the app converted its data, also [restore its database](./recover.md#2-restore-an-apps-database) from before the update.

A tag such as `latest` isn't updated by a normal deploy. To get its newest image, add `-e docker_pull_policy=always`.

## Upgrade the OS

```bash
just os-upgrade         # apt upgrade on every server
just os-upgrade pinas   # on one server; add -K if it asks for the sudo password
```

Only this command upgrades packages such as Docker, Tailscale, restic and the kernel. Upgrading Docker restarts the containers, so pick a quiet time. zellij and resticprofile don't come from apt: `just settings version` shows where their versions are set.

After a kernel or firmware upgrade, reboot the server and unlock its encrypted folders. On a Raspberry Pi, also [recreate the containers](#recreate-containers).

## Switch a part off

**A part of the server**, such as Tailscale or the backups: set its [switch](./config.md#the-parts) to `false` and deploy. The deploy removes the files it wrote. It never removes data, drives or installed packages. These parts need more than that:

| Setting | What stays | What you need to do |
|---|---|---|
| `backup_local_enabled` and `backup_cloud_enabled`, both off | The backups themselves, the dumps, and the logins | Restore what you need first, because this removes the commands in [recover.md](./recover.md). Switching one on again brings them back |
| `encrypted_folders` emptied | The encrypted files | Decrypt each folder first, because this removes the unlock script ([encryption.md](./encryption.md#turn-it-off)) |
| `tailscale_enabled` | Tailscale and its connection. It gets no more updates | |
| `pi_enabled`, `zram_enabled` | | Reboot |
| `storage_enabled` | Every drive stays mounted | |

**An app:** take it out of the server's `stacks` list and deploy all the apps.

```bash
just deploy stacks --limit pinas   # removes apps that left the list, deploys the others
```

This stops the app's containers and deletes `/opt/stacks/<app>`. The app's data stays, and so do the dumps of its database. Its data folders are listed under `volumes:` in its `compose.yml`, and you can delete them once you are sure.

If you deploy a single app by name, nothing is removed. Compose projects that you made yourself, in Dockge or in `/opt/stacks`, are never removed either.

Some apps need care:

- **`caddy`** also deletes this server's DNS records for its private domain.
- **`cloudflared`** also deletes its DNS records and the tunnel's rules. The empty tunnel stays until you delete it in the Cloudflare dashboard.
- **`tinyauth`**: first remove the label `caddy.import: tinyauth_forwarder` from any app you run by hand or in Dockge. If one still has it, Caddy rejects its whole configuration and no name opens.
- **`unlock-page`** needs a full deploy, because the `encryption` part removes its other half.
- **An app with a public hostname**: remove its entry from `cloudflared_ingress` too. Its DNS record [stays](./web-access.md#limits).

## Run an app by hand

You can take an app out of this repo and keep it running, managed on the server with `docker compose`. For example, `dozzle`:

1. **If the app is behind the login** (its `compose.yml` has `caddy.import: tinyauth_forwarder`), change two lines first. The next deploy disconnects Caddy from the app's own network, and drops the rule that says who may open the app. On the server, in `/opt/stacks/dozzle/compose.yml`:

   ```yaml
       labels:
         tinyauth.apps.dozzle.users.allow: you   # add: who may open it (you,friend for two); dozzle is the first part of its web name
   networks:
     default:
       name: tinyauth-apps                       # was login-${COMPOSE_PROJECT_NAME}
   ```

   ```bash
   cd /opt/stacks/dozzle && docker compose up -d   # apply it, then check that the web name still opens
   ```

2. On the server, delete the file that marks the folder as Ansible's. A deploy only removes folders that have it.

   ```bash
   rm /opt/stacks/dozzle/.deployed-by-ansible
   ```

3. On the laptop, take `dozzle` out of the server's `stacks`. If `app_users` has a line for it, that line still decides who may open the app, and the label above is ignored.
4. Run `just deploy '' --limit pinas`.

The folder, its `.env`, the containers and the web name stay. The deploy no longer does these things for the app:

- **Backups.** Its data is still copied, as part of the drive. Its database is no longer dumped first, and `x-not-backed-up` no longer applies ([backups.md](./backups.md#choose-what-is-backed-up)).
- **Secrets.** A change in the vault doesn't reach it. Edit its `.env` instead.
- **"Sign in with Tinyauth"**, for Gitea and Immich. Their own passwords still work. To keep the button, add the app to `tinyauth_config` yourself ([the form](./apps.md#choose-how-people-sign-in)).

To hand the app back:

1. [Copy its `compose.yml` to the laptop](#try-a-change-on-the-server), because the deploy overwrites the one on the server. It overwrites `.env` too, so if you changed a secret there, put the new value in the vault.
2. If you changed the two lines for the login when you took the app out, change them back in the copy. The network has to be `login-${COMPOSE_PROJECT_NAME}` again. Apps on `tinyauth-apps` can reach each other without the login.
3. Check that the file still names the right data folder. With a different one, the app starts empty.
4. Add the app to `stacks`, check that `app_users` names who may open it, and deploy it. For an app behind the login, include `caddy` and `tinyauth`:

   ```bash
   just deploy caddy,tinyauth,dozzle --limit pinas
   ```

## Retire a host

1. Set `stacks: []` in the server's `vars.yml` and deploy. This removes every app, and the DNS records of Caddy and the tunnel.

   ```bash
   just deploy '' --limit pinas
   ```

   If a new server uses the same `private_domain`, its DNS records are deleted too, because they have the same names. Deploy `caddy` on the new server right after this to create them again.

2. If it ran `cloudflared`, delete the empty tunnel in the Cloudflare dashboard, under Zero Trust, Networks, Tunnels.
3. Take the server out of `config/inventory.yml` and delete `config/host_vars/pinas/`. Delete every `config/stacks/<app>/compose.pinas.yml` too, or the next deploy stops with `A deploy would ignore these files`.
4. Remove the machine in the Tailscale admin console.

The data on its drives is untouched. To move it to a new server first, see [recover.md](./recover.md#4-rebuild-or-move-a-host).

## Deploy from CI

You can let a CI service, such as GitHub Actions, run the deploy instead of your laptop. The repo has no ready-made workflow for this. The job has to put the same things in place that your laptop has:

- **The tools** for Linux from [setup.md](./setup.md#1-install-the-tools-on-the-laptop), Docker's command line with Compose included.
- **`config/`**, cloned from [its git repository](./config.md#keep-config-in-git) into this repo's folder.
- **The vault password**, written to `config/.vault-pass` from a secret of the CI service.
- **An SSH key** that the servers accept, also from a secret, at the path that `ansible_ssh_private_key_file` in `config/inventory.yml` names.
- **A way to reach the servers.** If they are on your tailnet, the job has to join it first. Tailscale has a GitHub Action for that, which signs in with an OAuth client.

Then it runs the same commands as you do:

```bash
just deps     # install the Ansible collections and roles
just deploy
```

Whoever controls the CI job controls your servers and can read your vault. Use an SSH key and a Tailscale client that are only for this job, so that you can revoke them on their own.

## If it breaks

Find the first line that starts with `[ERROR]:`. [everyday-use.md](./everyday-use.md#a-deploy-failed) shows how to read one. When a check stopped the deploy, the message names the setting or file to fix. Fix it and run the same deploy again.

### `The deploy reads the stacks with docker compose, which is not installed on this computer`

Install Docker's command line with its Compose plugin on the laptop ([setup.md](./setup.md#1-install-the-tools-on-the-laptop)). It is only used to read files there.

### `No tag '<name>' in site.yml`

No part of the server has that name, and no server has it in `stacks`. The message lists the names you can use.

### `argument -t/--tags: expected one argument`

A flag stands where the app names go. Write `''` first: `just deploy '' --limit pinas`.

### `Missing sudo password`

The server's first deploy needs your sudo password, so add `-K`. That deploy sets up sudo without a password for the later ones.

### A task fails on `password_hash`

The Python that runs Ansible on your laptop lacks a library. Install it there:

```bash
ansible --version                             # the "python version" line ends with the path of that Python
<that path> -m pip install passlib bcrypt     # if you installed Ansible with uv, run the uv command in setup.md again instead
```
