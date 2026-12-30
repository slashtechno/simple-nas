# Set up

These steps take you from a fresh clone to a server that runs your apps. [Everyday use](./everyday-use.md#the-words-used-here) explains words that are new to you.

- For a second server, do step 2, then start at `just setup` in step 3. Add it to the inventory beside the first one. You have done the vault password and the git repository already.
- For [a second laptop](./config.md#set-up-a-second-laptop), or to [rebuild or move a server](./recover.md#4-rebuild-or-move-a-host), follow those steps instead.

## 1. Install the tools on the laptop

On macOS:

```bash
brew install ansible just uv
brew install docker docker-compose   # the command line only; skip this if you have Docker Desktop or OrbStack
```

On Linux, install `just`, `uv`, Python 3 and Docker's command line with Compose from your package manager, then Ansible:

```bash
# --with-executables-from: also install ansible-playbook and ansible-vault
# --with: libraries that Ansible needs to hash passwords
uv tool install ansible --with-executables-from ansible-core --with passlib --with bcrypt
```

Check that `docker compose version` prints a version, because every deploy needs it. If it doesn't work with Homebrew's Docker, `brew info docker-compose` shows a line to add to `~/.docker/config.json`.

You also need:

- A password manager.
- A Tailscale account, unless you set `tailscale_enabled: false` ([network.md](./network.md)).
- A domain on Cloudflare, if you want `https://` names for your apps ([web-access.md](./web-access.md)).
- `rclone`, if you want to back up to Google Drive.

## 2. Install the OS on the host

Install Raspberry Pi OS, Debian or Ubuntu on the server, with SSH turned on and your SSH key added. For a Raspberry Pi, Raspberry Pi Imager can do both.

## 3. Clone the repo and create `config/`

```bash
git clone <this repo> simple-nas && cd simple-nas
just deps            # install the Ansible collections and roles
just setup pinas     # pinas is a nickname for the server; choose your own
```

`just setup` creates `config/`, with settings to fill in and random passwords in the encrypted vaults. It doesn't touch the server, and running it again only adds what is missing.

1. Copy `config/.vault-pass` into your password manager. Without it you can't open the vaults or the backups.
2. In `config/inventory.yml`, replace the example `pi` with your server. Use the nickname you gave `just setup`, and set `ansible_host` to the server's address on your home network and `ansible_user` to the user you log in as. Set `ansible_ssh_private_key_file` to your SSH key, such as `~/.ssh/id_ed25519`.
3. [Put `config/` in a private git repository](./config.md#keep-config-in-git), so that you have a copy outside this laptop.

## 4. Fill in your values

1. In `config/group_vars/all/vars.yml`, set `timezone` and `ssh_authorized_keys`. If you use a domain, set `cloudflare_zones` too.
2. If the server has new drives for data, [prepare them](./drives.md#prepare-a-drive), which gives you the UUID of each.
3. In `config/host_vars/pinas/vars.yml`, set your `drives` ([drives.md](./drives.md#write-the-drives-list)) and choose the apps:

   ```yaml
   stacks: [caddy, tinyauth, ntfy, dozzle, homepage]   # caddy and tinyauth first, homepage last
   private_domain: pinas.example.com
   ```

   [This list](../ansible/stacks/README.md) says what each app needs. Backups and encryption are off until you [switch them on](./config.md#the-parts).
4. Add the secrets that only you can supply, such as the Cloudflare tokens. `just setup` listed them, and the comments in `config.example/`'s vault files explain each one. Open the vaults with `just edit vault --all` (every server) and `just edit vault --host pinas` (this one).

Your logins and their passwords are in the shared vault, under `vault_users`: `you` for the login page, `you-dav` for Copyparty and `you-phone` for the ntfy app. If you rename one, change it in the server's `vars.yml` too.

## 5. Prepare the host

```bash
just deploy storage,base,tailscale --limit pinas -K   # -K: ask for the sudo password, on this first run only
ssh <user>@<LAN address> sudo tailscale up            # open the link it prints, to add the server to your tailnet
```

Then do [steps 3 and 4 of Join the tailnet](./network.md#join-the-tailnet): set `ansible_host` to the server's tailnet name, and turn off key expiry.

If you don't use Tailscale, set `tailscale_enabled: false` in the server's `vars.yml`, leave `tailscale` out of the first command and skip the rest. Also leave out `private_domain`, `caddy`, `tinyauth` and every app that [needs them](../ansible/stacks/README.md), because private names need the tailnet.

## 6. Create the encrypted folders

Skip this step unless you set `encrypted_folders`.

```bash
just deploy encryption --limit pinas   # install the encryption scripts on the server
```

Then follow [Set up a folder](./encryption.md#set-up-a-folder) for each one.

## 7. Preview, then deploy

```bash
just check-config               # look for mistakes in config/, without touching the server
just preview '' --limit pinas   # '' means everything; shows what would change
just deploy '' --limit pinas
```

On a new server, [the preview can stop with an error](./deploy.md#preview-a-deploy) that the deploy doesn't have. If the deploy stops at Caddy because of the Tailscale address, the server hasn't joined the tailnet yet (step 5).

When it has worked, commit and push `config/`.

## 8. Reboot once

The drive mounts and a Raspberry Pi's memory limits are only complete after a reboot.

```bash
ssh <user>@pinas.<tailnet>.ts.net sudo reboot
just unlock pinas                                          # only with encrypted folders, and after every boot
just deploy '' --limit pinas -e docker_recreate=always     # only on a Raspberry Pi, so that memory limits apply
```

## 9. Check it

1. On a device in your tailnet, open `https://dozzle.pinas.example.com`. You should see the Tinyauth login page first.
2. If you installed Dockge, [finish its setup](../ansible/stacks/dockge/README.md).
3. Copy `vault_restic_password` from the shared vault (`just edit vault --all`) into your password manager. No backup can be opened without it.
4. If you switched backups on, run the first one ([backups.md](./backups.md#switch-backups-on)) and practise [restoring a file](./recover.md#1-restore-files-or-a-folder). `just backups pinas` shows when each backup last worked.
5. If you set up alerts, [send a test alert](./alerts.md#send-a-test-alert).

Next, read [everyday-use.md](./everyday-use.md), which explains how to use and change the server.

If a step fails, look in [deploy.md](./deploy.md#if-it-breaks), then in [troubleshooting.md](./troubleshooting.md).
