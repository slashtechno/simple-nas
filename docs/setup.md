# Set up

A fresh clone to a host running its stacks. A later host starts at `just setup` in step 3. The words used here are in [overview.md](./overview.md).

Other paths: [a second laptop](./config.md#set-up-a-second-laptop); moving a host or rebuilding a lost one ([recover.md](./recover.md)).

## 1. Install the tools on the laptop

On macOS:

```bash
brew install ansible just uv rclone
brew install docker docker-compose   # the command line only; Docker Desktop or OrbStack brings both too
```

On Linux, install just, uv, rclone, and Docker's command line with its Compose plugin from your package manager, then Ansible:

```bash
# --with-executables-from: also install ansible-playbook and ansible-vault; --with: the password hashing Tinyauth's users need
uv tool install ansible --with-executables-from ansible-core --with passlib --with bcrypt
```

Python 3 is needed too. `rclone` is only for a Google Drive backup. `docker compose version` must print a version: every deploy reads the stacks with it. No Docker engine has to run on the laptop.

Homebrew's `docker-compose` prints, when it installs, the line for `~/.docker/config.json` that lets `docker compose` find it.

You also need a password manager; a Tailscale account, unless the host sets `tailscale_enabled: false` ([network.md](./network.md)); and for `https://` names a domain on Cloudflare, plus Tailscale for private names ([web-access.md](./web-access.md)).

## 2. Install the OS on the host

Install a Debian-family OS (Raspberry Pi OS, Debian, Ubuntu) on the host's root drive, with SSH, Python and your SSH key; Raspberry Pi Imager sets SSH and the key for a Pi.

## 3. Clone the repo and create `config/`

```bash
git clone <this repo> simple-nas && cd simple-nas
just deps            # install the Ansible collections and roles
just setup pinas     # pinas: the host's nickname, your choice
```

`just setup` creates `config/` from `config.example/`, the host's `vars.yml`, both vaults with random secrets, your first login (`you`, with random passwords), and `config/.vault-pass`. It never touches the host; a rerun adds only what is missing.

1. Copy `config/.vault-pass` into your password manager. Without it neither the vaults nor the backups open.
2. In `config/inventory.yml`, replace the example `pi` entry with your host, under the nickname you gave `just setup`. Set `ansible_host` to its LAN address for this first deploy.
3. [Put `config/` in a private git repository](./config.md#keep-config-in-git). It is the only copy of your settings off this laptop.

## 4. Fill in your values

What each file holds: [config.md](./config.md). `just settings <word>` finds a setting and its comment.

1. In `config/group_vars/all/vars.yml`, set `timezone` and `ssh_authorized_keys`, and `cloudflare_zones` if you use a domain.
2. In `config/host_vars/pinas/vars.yml`, set `drives` ([drives.md](./drives.md)) and the parts this host runs ([the parts](./overview.md#the-parts)):

   ```yaml
   stacks: [caddy, tinyauth, ntfy, dozzle, homepage]   # caddy first, tinyauth before the apps that sign in through it, homepage last
   private_domain: pinas.example.com
   ```

   Each part's page says what it needs, such as a second drive for the [local backup](./backups.md); each app's notes are in [ansible/stacks/README.md](../ansible/stacks/README.md).
3. Add the secrets `just setup` listed at its end that your stacks use, such as the Cloudflare tokens for `caddy`. The comments in `config.example/`'s vaults explain each one. Your logins are in `vault_users` in the shared vault: `you` for the login page, `you-dav` for Copyparty and `you-phone` for the ntfy app. To use other names, rename them there and in the host's `app_users`, `ntfy_access` and `copyparty_folders` ([login.md](./login.md#add-a-user-or-change-a-password)).

   ```bash
   just edit vault --all          # secrets every host shares
   just edit vault --host pinas   # this host's secrets
   ```

## 5. Prepare the host

```bash
just deploy storage,base,tailscale --limit pinas -K   # -K: ask for the sudo password (this first run only)
ssh <user>@<LAN address> sudo tailscale up            # open the link it prints to join the tailnet
```

Without Tailscale, leave `tailscale` out of the first line, skip the second and keep the LAN address. Otherwise set `ansible_host` in `config/inventory.yml` to the host's tailnet name (`pinas.<tailnet>.ts.net`), and turn off the host's key expiry in the Tailscale admin console ([network.md](./network.md#join-the-tailnet)).

## 6. Create the encrypted folders

Skip this step without `encrypted_folders`. Do it before any stack writes into the folders.

```bash
just deploy encryption --limit pinas   # install the encryption scripts on the host
```

Then set up each folder as [Set up a folder](./encryption.md#set-up-a-folder) describes.

## 7. Preview, then deploy

```bash
just check-config               # check config/ on the laptop alone
just preview '' --limit pinas   # '': every role and stack; shows what would change, changes nothing
just deploy '' --limit pinas
```

A preview does not start a stack new to the host ([Preview a deploy](./deploy.md#preview-a-deploy)). Caddy stops the deploy until the host has joined the tailnet (step 5).

## 8. Reboot once

The drives' automount ([drives.md](./drives.md)) and a Pi's memory cgroup ([host.md](./host.md)) start at boot; a Pi's containers are then [recreated](./deploy.md#recreate-containers).

```bash
ssh <user>@pinas.<tailnet>.ts.net sudo reboot
just unlock pinas                                          # only with encrypted folders; asks for the passphrase, after every boot
just deploy '' --limit pinas -e docker_recreate=always     # only on a Pi
```

## 9. Check it

1. From a device on the tailnet, open `https://<stack>.pinas.example.com`. An app behind the login asks for a Tinyauth login first ([login.md](./login.md)); one with its own login shows it.
2. With Dockge, finish its first sign-in ([its notes](../ansible/stacks/dockge/README.md)).
3. List the backup jobs, run the first backup and practise a restore ([backups.md](./backups.md), [recover.md](./recover.md)).

   ```bash
   just backups pinas   # each job's last run and result, and the next runs
   ```

4. If you set up alerts, send a test alert ([alerts.md](./alerts.md#send-a-test-alert)).

When a step fails: [deploy problems](./deploy.md#if-it-breaks), then [troubleshooting.md](./troubleshooting.md).
