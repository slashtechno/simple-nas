# Overview

## The system

You keep your settings on a laptop. A command there, `just deploy`, connects to each server over SSH, sets it up, and starts the apps you chose in Docker. [how-it-works.md](./how-it-works.md) explains the steps.

```mermaid
flowchart LR
  subgraph laptop ["Your laptop"]
    repo["This repo<br/>the code, and apps you can choose"]
    config["config/<br/>your settings, secrets and own apps"]
  end
  subgraph server ["Each server"]
    parts["Parts of the server<br/>drives, Tailscale, backups"]
    apps["Apps in Docker"]
    drives[("Data drives")]
    parts --> drives
    apps --> drives
  end
  laptop -- "just deploy, over SSH" --> server
```

## Vocabulary

- **Host**: a server that you manage from the laptop. It runs Debian, Ubuntu or Raspberry Pi OS.
- **`config/`**: the folder on your laptop with everything that is yours ([config.md](./config.md)).
- **Setting**: a named value in a `vars.yml` file, such as `timezone` ([config.md](./config.md#find-or-change-a-setting)).
- **Vault**: an encrypted file with your passwords and tokens ([config.md](./config.md#edit-a-secret)).
- **Stack**: an app as a folder with a Docker Compose file. A server runs the ones in its `stacks` list ([apps.md](./apps.md)).
- **Role**, or host role: the code that sets up one part of the server itself, such as the backups.
- **Drive role**: what you use a drive for: `fast`, `primary` or `backup` ([drives.md](./drives.md)).
- **Tailnet**: your private Tailscale network ([network.md](./network.md)).
- **Private domain**: the domain under which a server's apps get `https://` names, such as `dozzle.pinas.example.com`. These private names open only on your tailnet ([web-access.md](./web-access.md)).
- **Public hostname**: a name that anyone on the internet can open, through a Cloudflare Tunnel ([web-access.md](./web-access.md#publish-a-public-hostname)).
- **Behind the login**: an app that you can open only after you sign in on the Tinyauth login page ([login.md](./login.md)).
- **Ansible user**: the account on the server that a deploy logs in with. Backups run as this user too.

## The parts

Write these in `config/host_vars/<host>/vars.yml`. Switching a part off removes what it set up, with [a few exceptions](./deploy.md#switch-a-part-off).

| Part | Switch | Default | Page |
|---|---|---|---|
| Base: packages, Docker, SSH keys | always on | | [host.md](./host.md) |
| Terminal tools | `terminal_tools_enabled` | `true` | [host.md](./host.md) |
| Memory limits on a Raspberry Pi | `pi_enabled` | `auto` (on a Pi) | [host.md](./host.md) |
| Compressed swap (zram) | `zram_enabled` | `false` | [host.md](./host.md) |
| Drives | `storage_enabled` | `true` | [drives.md](./drives.md) |
| Mount USB drives when plugged in | `usb_automount_enabled` | `false` | [drives.md](./drives.md) |
| Tailscale | `tailscale_enabled` | `true` | [network.md](./network.md) |
| Wi-Fi power saving off | `wifi_powersave_off_enabled` | `false` | [network.md](./network.md) |
| Direct Ethernet link to a laptop | `direct_link_enabled` | `false` | [network.md](./network.md) |
| Connectivity watchdog | `connectivity_watchdog_enabled` | `false` | [network.md](./network.md) |
| Encrypted folders | `encrypted_folders` (a list) | `[]` | [encryption.md](./encryption.md) |
| Backups | `backup_local_enabled`, `backup_cloud_enabled` | `false` | [backups.md](./backups.md) |
| Phone alerts | `system_alert_to`, `unlock_alert_to`, `scrutiny_alert_to` | `""` (off) | [alerts.md](./alerts.md) |
| Apps | `stacks` (a list) | `[]` | [ansible/stacks/README.md](../ansible/stacks/README.md) |
| "Sign in with Tinyauth" in an app | `copyparty_sso_enabled`, `gitea_sso_enabled`, `immich_sso_enabled` | `false` | [login.md](./login.md) |
| Who may open each app | `app_users` | `{}` (nobody) | [login.md](./login.md#decide-who-may-open-an-app) |

## Pick what you use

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
private_domain: pinas.example.com
cloudflared_ingress:
  - hostname: app.example.com
    service: "http://myapp:8080"   # an app on the `stacks` Docker network
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data, fstype: btrfs, roles: [fast, primary] }
```
