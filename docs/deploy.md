# Deploy

How to apply your changes to the servers, update apps, and switch things off. The usual steps for a change, and how to undo one, are in [everyday-use.md](./everyday-use.md#make-a-change). `just --list` shows every command, and you can run them from any folder in the repo.

## Deploy part of the system

```bash
just deploy                               # everything, on every server
just deploy immich,dozzle --limit pinas   # two apps, on one server
just deploy '' --limit pinas              # everything, on one server
```

The first argument says what to deploy, separated by commas: an app's folder name, `stacks` for all the apps, or a part of the server (`storage`, `base`, `pi`, `zram`, `tailscale`, `encryption`, `connectivity_watchdog` or `backup`). To deploy everything with a flag, write `''` first, as in the last line.

The flags after it go to Ansible as they are:

- `--limit pinas` deploys to one server, and `--limit pinas,otherhost` to two.
- `-K` asks for your sudo password, which only a server's first deploy needs.
- `-e name=value` changes a setting for this run only.

`just deploy immich` runs `ansible-playbook site.yml --tags immich` in the `ansible/` folder. `just preview` adds `--check --diff`.

## Preview a deploy

```bash
just preview immich --limit pinas   # takes the same arguments as deploy
```

It shows the lines that would change in each file on the server, and changes nothing. For a file with secrets, such as an app's `.env`, it only says that the file would change. For an app that is new to the server, it shows only the files. On a new server, a preview can fail because it needs something that only a real deploy installs.

`just check-config` looks for mistakes in `config/` and your own apps without connecting to a server. It also takes `--limit pinas`.

## Try a change on the server

Each app on the server is an ordinary Compose project in `/opt/stacks/<app>`. You can try a change there first, but the next deploy of that app overwrites it.

```bash
ssh <user>@<server's address>
cd /opt/stacks/dozzle
nano compose.yml
docker compose up -d      # apply it; docker compose logs -f shows how it goes
```

After a change to a config file in the folder, run `docker compose restart` instead.

To keep the change, copy the file back to the laptop: to `config/stacks/<app>/` for an app of your own, or to the repo for one that came with it.

```bash
scp <user>@<server's address>:/opt/stacks/dozzle/compose.yml ansible/stacks/dozzle/compose.yml
git diff                              # should show your change and nothing else
just preview dozzle --limit pinas     # should show no change to compose.yml
git commit -am "Dozzle: ..."
```

Every server that runs Dozzle uses that file. To change one server only, see [apps.md](./apps.md#change-a-shipped-stack). To undo the change instead, run `just deploy dozzle --limit pinas`.

Don't edit `.env` or `compose.lists.yml` this way: the deploy makes them from your vault and `vars.yml`, so change those.

## Recreate containers

```bash
just deploy '' --limit pinas -e docker_recreate=always   # an app's name in place of '' recreates only that app
```

A container keeps the memory limits and folders it was created with, and a deploy doesn't notice when something outside the Compose file changes. Run this command:

- After you moved data, or changed where a drive is mounted ([drives.md](./drives.md)).
- On a Raspberry Pi, after its first reboot and after a firmware upgrade, so that [memory limits](./host.md#enforce-memory-limits-on-a-raspberry-pi) apply.

If the server has encrypted folders, [unlock](./encryption.md#unlock-after-a-boot) them first.

## Update an image

Nothing updates by itself or tells you about new versions, so follow the releases of your apps.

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

If there is no image for your server's processor, the deploy stops and the old containers keep running.

To go back, write the old version again and deploy. If the app converted its data, also [restore its database](./recover.md#2-restore-an-apps-database) from before the update.

A tag such as `latest` isn't updated by a normal deploy. To get its newest image, add `-e docker_pull_policy=always`.

## Upgrade the OS

```bash
just os-upgrade         # apt upgrade on every server
just os-upgrade pinas   # on one server; add -K if it asks for the sudo password
```

Only this command upgrades packages such as Docker, Tailscale, restic and the kernel. Upgrading Docker restarts the containers, so pick a quiet time. zellij and resticprofile don't come from apt: `just settings version` shows where their versions are set.

After a kernel or firmware upgrade, reboot the server and unlock its encrypted folders. On a Raspberry Pi, also [recreate the containers](#recreate-containers).

## Switch a part off

**A part of the server**, such as Tailscale or the backups: set its [switch](./config.md#the-parts) to `false` and deploy. The deploy removes the files it wrote. It never removes data, drives or installed packages. Some parts need more:

- **Encrypted folders:** decrypt each folder before you empty `encrypted_folders`, because the deploy removes the unlock script ([encryption.md](./encryption.md#turn-it-off)).
- **Backups:** when both switches are off, the backups, the dumps and the logins stay, but the commands in [recover.md](./recover.md) are gone. Restore what you need first, or switch one on again to get them back.
- **Tailscale** stays installed and connected, but gets no more updates.
- **`pi_enabled` and `zram_enabled`** take effect after a reboot.
- **`storage_enabled`** leaves every drive mounted.

**An app:** take it out of the server's `stacks` list and deploy all the apps. A deploy of a single app removes nothing.

```bash
just deploy stacks --limit pinas   # removes apps that left the list, deploys the others
```

The app's data and database dumps stay. Its data folders are under `volumes:` in its `compose.yml`; delete them once you are sure. Compose projects that you made yourself, in Dockge or in `/opt/stacks`, are never removed.

Some apps need care:

- **`caddy`** also deletes this server's DNS records for its private domain.
- **`cloudflared`** also deletes its DNS records and the tunnel's rules. The empty tunnel stays until you delete it in the Cloudflare dashboard.
- **`tinyauth`**: first remove the label `caddy.import: tinyauth_forwarder` from any app you run by hand or in Dockge. If one still has it, Caddy rejects its whole configuration and no name opens.
- **`unlock-page`** needs a full deploy, because the `encryption` part removes its other half.
- **An app with a public hostname**: remove its entry from `cloudflared_ingress` too. Its DNS record [stays](./web-access.md#limits).

## Retire a host

The data on the server's drives is not touched. To move it to a new server first, see [recover.md](./recover.md#4-rebuild-or-move-a-host).

1. Set `stacks: []` in the server's `vars.yml` and deploy. This removes every app, and the DNS records of Caddy and the tunnel.

   ```bash
   just deploy '' --limit pinas
   ```

   If a new server uses the same `private_domain`, its DNS records are deleted too, because they have the same names. Deploy `caddy` on the new server right after this to create them again.

2. If it ran `cloudflared`, delete the empty tunnel in the Cloudflare dashboard, under Zero Trust, Networks, Tunnels.
3. Take the server out of `config/inventory.yml` and delete `config/host_vars/pinas/`. Delete every `config/stacks/<app>/compose.pinas.yml` too, or the next deploy stops with `A deploy would ignore these files`.
4. Remove the machine in the Tailscale admin console.

## Run an app by hand

You can keep an app running but manage it on the server with `docker compose`, without deploys. For example, `dozzle`:

1. **If the app is behind the login** (its `compose.yml` has `caddy.import: tinyauth_forwarder`), change two lines first. Otherwise the next deploy disconnects Caddy from the app, and drops the rule that says who may open it. On the server, in `/opt/stacks/dozzle/compose.yml`:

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

The folder, its `.env`, the containers and the web name stay. From then on:

- **Its database is not dumped before a backup**, and `x-not-backed-up` doesn't apply. Its data is still copied, as part of the drive.
- **A change in the vault doesn't reach it.** Edit its `.env` instead.
- **"Sign in with Tinyauth" stops working** for Gitea and Immich, but their own passwords still work. To keep the button, add the app to `tinyauth_config` yourself ([the form](./apps.md#2-a-sign-in-with-tinyauth-button)).

To hand the app back:

1. [Copy its `compose.yml` to the laptop](#try-a-change-on-the-server), because the deploy overwrites the one on the server. It overwrites `.env` too, so if you changed a secret there, put the new value in the vault.
2. If you changed the two lines for the login, change them back in the copy. Apps on the network `tinyauth-apps` can reach each other without the login.
3. Check that the file still names the right data folder. With a different one, the app starts empty.
4. Add the app to `stacks`, check that `app_users` names who may open it, and deploy it. For an app behind the login, include `caddy` and `tinyauth`:

   ```bash
   just deploy caddy,tinyauth,dozzle --limit pinas
   ```

## Deploy from CI

A CI service, such as GitHub Actions, can run `just deps` and `just deploy` instead of your laptop. There is no ready-made workflow for this. The job needs:

- **The tools** for Linux from [setup.md](./setup.md#1-install-the-tools-on-the-laptop), including Docker's command line with Compose.
- **`config/`**, cloned from [its git repository](./config.md#keep-config-in-git) into this repo's folder.
- **The vault password**, written to `config/.vault-pass` from a secret of the CI service.
- **An SSH key** that the servers accept, also from a secret, at the path that `ansible_ssh_private_key_file` in `config/inventory.yml` names.
- **A way to reach the servers.** Tailscale has a GitHub Action that joins your tailnet with an OAuth client.

Whoever controls the CI job controls your servers and can read your vault. Use an SSH key and a Tailscale client that are only for this job, so that you can revoke them on their own.

## If it breaks

Find the first line that starts with `[ERROR]:`. [everyday-use.md](./everyday-use.md#a-deploy-failed) shows how to read it. Fix the cause and run the same deploy again.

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
