# Config

`config/` is the folder on your laptop that holds everything about your servers: their addresses, your settings, your secrets and your own apps. `just setup <host>` creates it. This repo's git ignores the folder, so [give it a git repository of its own](#keep-config-in-git).

## Find or change a setting

```bash
just settings                 # every setting: what it does, its default and your own value
just settings copyparty       # only settings with "copyparty" in their name
just edit vars --all          # open the settings for every server
just edit vars --host pinas   # open the settings of one server
```

`just edit` needs `uv`. It uses the editor in `$VISUAL` or `$EDITOR`, or lets you pick one. After a change, [deploy](./deploy.md) to apply it.

| File | What it holds |
|---|---|
| `config/inventory.yml` | Your servers: a nickname for each (`<host>` below), and how to SSH in |
| `config/group_vars/all/vars.yml` | Settings for every server |
| `config/host_vars/<host>/vars.yml` | Settings for one server, such as its `stacks` and `drives` |
| `config/group_vars/all/vault.yml` | Secrets for every server |
| `config/host_vars/<host>/vault.yml` | Secrets for one server |
| `config/stacks/<name>/` | Your own apps, and your changes to those that come with the repo ([apps.md](./apps.md)) |

If a setting is in both `vars.yml` files, the server's own value replaces the shared one completely, also when it is a list. If a secret is in both vaults, the server's own value is used.

An app's port, version, memory limit and web name are not settings. They are in its [Compose file](./apps.md#change-a-shipped-stack). For an app of your own, that file can [use values from `vars.yml`](./apps.md#what-a-compose-file-can-use).

If you misspell a setting, `just check-config` and every deploy print a `WARNING` with its name and carry on without it.

## The parts

Write these in `config/host_vars/<host>/vars.yml`. Switching a part off removes what it set up, with [a few exceptions](./deploy.md#switch-a-part-off).

| Part | Switch | Default | Page |
|---|---|---|---|
| Base: packages, Docker, SSH keys | always on | | [host.md](./host.md) |
| Terminal tools | `terminal_tools_enabled` | `true` | [host.md](./host.md#use-the-terminal-tools) |
| Memory limits on a Raspberry Pi | `pi_enabled` | `auto` (on a Pi) | [host.md](./host.md#enforce-memory-limits-on-a-raspberry-pi) |
| Compressed swap (zram) | `zram_enabled` | `false` | [host.md](./host.md#add-compressed-swap) |
| Drives | `storage_enabled` | `true` | [drives.md](./drives.md) |
| Mount USB drives when plugged in | `usb_automount_enabled` | `false` | [drives.md](./drives.md#mount-plugged-in-usb-drives) |
| Tailscale | `tailscale_enabled` | `true` | [network.md](./network.md) |
| Wi-Fi power saving off | `wifi_powersave_off_enabled` | `false` | [network.md](./network.md#turn-off-wi-fi-power-saving) |
| Direct Ethernet link to a laptop | `direct_link_enabled` | `false` | [network.md](./network.md#set-up-a-direct-ethernet-link) |
| Connectivity watchdog | `connectivity_watchdog_enabled` | `false` | [network.md](./network.md#turn-on-the-connectivity-watchdog) |
| Encrypted folders | `encrypted_folders` (a list) | `[]` | [encryption.md](./encryption.md) |
| Backups | `backup_local_enabled`, `backup_cloud_enabled` | `false` | [backups.md](./backups.md) |
| Phone alerts | `system_alert_to`, `unlock_alert_to`, `scrutiny_alert_to` | `""` (off) | [alerts.md](./alerts.md) |
| Apps | `stacks` (a list) | `[]` | [ansible/stacks/README.md](../ansible/stacks/README.md) |
| "Sign in with Tinyauth" in an app | `copyparty_sso_enabled`, `gitea_sso_enabled`, `immich_sso_enabled` | `false` | [login.md](./login.md#let-an-app-sign-in-through-tinyauth) |
| Who may open each app | `app_users` | `{}` (nobody) | [login.md](./login.md#decide-who-may-open-an-app) |

### Pick what you use

Every part works without the others. Here are two examples of a server's `vars.yml`.

**Only Tailscale and backups**, with no apps:

```yaml
pi_enabled: false   # on a Raspberry Pi: don't change how it boots
backup_local_enabled: true
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data, fstype: btrfs, roles: [fast, primary] }
  - { uuid: "2222-BBBB", mount: /mnt/backup, fstype: ext4, roles: [backup] }
```

**Dockge and a Cloudflare Tunnel**. Caddy and Tinyauth are in the list because Dockge opens only behind the login.

```yaml
stacks: [caddy, tinyauth, cloudflared, dockge]
app_users: {"*": [you]}   # who may open the apps behind the login
private_domain: pinas.example.com   # needs cloudflare_zones: [example.com] in the settings for every server
cloudflared_ingress:
  - hostname: app.example.com
    service: "http://myapp:8080"   # an app on the `stacks` Docker network
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data, fstype: btrfs, roles: [fast, primary] }
```

## Edit a secret

```bash
just edit vault --all          # secrets for every server
just edit vault --host pinas   # secrets for one server
```

The file is decrypted while your editor is open and encrypted again when you close it. The password for this is in `config/.vault-pass`. Keep a copy of it in your password manager, never in git. If you lose it, follow [these steps](./recover.md#if-you-lost-the-vault-password).

- **People and their passwords** are all in one entry, `vault_users` ([login.md](./login.md#add-a-user-or-change-a-password)).
- **An app's secret** is named `vault_<app>_<what>`, such as `vault_myapp_password`. The app's Compose file then [uses it](./apps.md#what-a-compose-file-can-use) as `${MYAPP_PASSWORD}`. Write each secret on its own line, not grouped under one `vault_myapp`. If the app gets the wrong value, [follow the secret](./apps.md#follow-a-secret-into-a-container).
- **The other secrets** are explained in the comments of `config.example/`'s vault files.

`just setup <host>` adds random values for secrets that are missing and never changes one you have. A deploy stops while a secret still holds a `change-me-…` example, because anyone can read the examples in this repo.

The first line of a vault file must start with `$ANSIBLE_VAULT`. If it doesn't, the file is not encrypted. To encrypt it, run this in the `ansible/` folder:

```bash
ansible-vault encrypt ../config/group_vars/all/vault.yml
```

## Keep `config/` in git

This gives you a copy outside the laptop and a history of your changes. The vault files stay encrypted. Don't host this repository on one of the servers it configures, because you would lose both together.

```bash
cd config && git init -b main                                        # from the repo root; -b: the branch's name
cp ../config.example/.gitignore ../config.example/.gitattributes .   # .gitignore keeps .vault-pass out of git
git add -A && git commit -m config                                   # -A: every file that is not ignored
git remote add origin <private repo URL> && git push -u origin main  # -u: later, git push is enough
```

Commit and push after each change. If you use two laptops, run `git pull` before you deploy, or the deploy puts older settings back on the servers.

`git diff` shows changes to a vault file as encrypted text. To see them decrypted, run the command in the comment at the top of `config/.gitattributes` once on each laptop.

## Set up a second laptop

1. [Install the tools](./setup.md#1-install-the-tools-on-the-laptop), clone this repo and run `just deps`.
2. Clone `config/` into the repo's folder, then create `config/.vault-pass` with the vault password from your password manager:

   ```bash
   git clone <config repo URL> config
   chmod 600 config/.vault-pass         # after you created it; 600: only you can read it
   ```

3. From the first laptop, [add the new one's SSH key](./host.md#add-an-ssh-key) to your servers. If the first laptop is gone, follow [the steps for a lost laptop](./recover.md#if-you-lost-the-laptop).
