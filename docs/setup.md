# Set up

A fresh clone to a host running its stacks. The steps are the same for the first host and for each one after; a later host starts at `just setup` in step 3. The words used here are in [overview.md](./overview.md).

Other paths: [a second laptop](./config.md#set-up-a-second-laptop), and moving a host or rebuilding a lost one ([recover.md](./recover.md)).

## 1. Install the tools on the laptop

```bash
brew install ansible just uv rclone   # macOS
uv tool install ansible               # Linux: Ansible this way; just, uv and rclone from your package manager
```

Python 3 is needed too. `rclone` is only for a Google Drive backup, and the Docker CLI only for `just check`.

You also need a Tailscale account and a password manager. For `https://` names you need a domain on Cloudflare ([web-access.md](./web-access.md) lists the token and zone ID).

## 2. Install the OS on the host

Install a Debian-family OS (Raspberry Pi OS, Debian, Ubuntu) on the host's root drive, with SSH, Python and your SSH key. Raspberry Pi Imager sets SSH and the key for a Pi. Docker must not be installed as a snap: the deploy stops if it is.

## 3. Clone the repo and create `config/`

```bash
git clone <this repo> simple-nas && cd simple-nas
just deps            # install the Ansible collections and roles
just setup pinas     # pinas: the host's nickname, your choice
```

`just setup` creates `config/` from `config.example/`, the host's `vars.yml`, both vaults with random secrets, and `config/.vault-pass`. It never touches the host, and a rerun adds only what is missing.

1. Copy `config/.vault-pass` into your password manager. Without it neither the vaults nor the backups open.
2. In `config/inventory.yml`, replace the example `pi` entry with your host, under the nickname you gave `just setup`. Set `ansible_host` to its LAN address for this first deploy.

## 4. Fill in your values

What each file is for: [config.md](./config.md). `just settings <word>` finds a setting and its comment.

1. In `config/group_vars/all/vars.yml`, set `timezone` and `ssh_authorized_keys`, and `cloudflare_zones` if you use a domain.
2. In `config/host_vars/pinas/vars.yml`, set `drives` ([drives.md](./drives.md)) and the parts this host runs ([the parts](./overview.md#the-parts)):

   ```yaml
   stacks: [caddy, tinyauth, ntfy, dozzle, immich, copyparty, homepage]   # caddy first, tinyauth before the apps, homepage last
   caddy_private_domains: [pinas.example.com]
   backup_local_enabled: true
   ```

   Each choice has its page: names and `https://` in [web-access.md](./web-access.md), logins in [login.md](./login.md), backups in [backups.md](./backups.md), `encrypted_folders` in [encryption.md](./encryption.md), and each app in [ansible/stacks/README.md](../ansible/stacks/README.md).
3. Add the secrets `just setup` listed at its end, those your stacks use. The comments in `config.example/`'s vaults explain each one.

   ```bash
   just edit vault --all          # secrets every host shares
   just edit vault --host pinas   # this host's secrets
   ```

## 5. Prepare the host

```bash
just deploy storage,base,tailscale --limit pinas -K   # -K: ask for the sudo password (this first run only)
ssh <user>@<LAN address> sudo tailscale up            # open the link it prints to join the tailnet
```

Then set `ansible_host` in `config/inventory.yml` to the host's tailnet name (`pinas.<tailnet>.ts.net`), which works from any network, and turn off the host's key expiry in the Tailscale admin console ([network.md](./network.md)).

## 6. Create the encrypted folders

Skip this step without `encrypted_folders`. Do it before any stack writes into the folders.

```bash
just deploy encryption --limit pinas   # install the encryption scripts on the host
```

Then set up each folder as [encryption.md](./encryption.md) describes.

## 7. Preview, then deploy

```bash
just preview '' --limit pinas   # '': every role and stack; shows what would change, changes nothing
just deploy '' --limit pinas
```

A preview does not start a stack that is new to the host ([Preview a deploy](./deploy.md#preview-a-deploy)). Caddy stops the deploy until the host has joined the tailnet (step 5).

## 8. Reboot once

The drives' automount ([drives.md](./drives.md)) and a Pi's memory cgroup ([host.md](./host.md)) start at boot.

```bash
ssh <user>@pinas.<tailnet>.ts.net sudo reboot
just unlock pinas                                          # only with encrypted folders; asks for the passphrase, after every boot
just deploy '' --limit pinas -e docker_recreate=always     # only on a Pi: recreate the containers so their memory limits apply
```

Why the last line: [Recreate containers](./deploy.md#recreate-containers).

## 9. Check it

1. From a device on the tailnet, open `https://<stack>.pinas.example.com`. Tinyauth asks for a login first ([login.md](./login.md)).
2. With Dockge, finish its first sign-in ([its notes](../ansible/stacks/dockge/README.md)).
3. List the backup jobs, then run the first backup and practise a restore ([backups.md](./backups.md), [recover.md](./recover.md)).

   ```bash
   just backups pinas   # each job's last run and result, and the next runs
   ```

4. Send a test alert ([alerts.md](./alerts.md)).

When a step fails: [deploy problems](./deploy.md#if-it-breaks), then [troubleshooting.md](./troubleshooting.md).
