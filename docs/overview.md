# Overview

## Vocabulary

- **Laptop**: where you run `just` and keep every file.
- **Host**: a Debian-family machine Ansible manages over SSH.
- **`config/`**: the laptop folder with your inventory, settings, secrets and own stacks ([config.md](./config.md)).
- **Setting**: a named value with a default, overridden in `config/`: the hosts' parts, drives, people and folders ([config.md](./config.md#find-or-change-a-setting)). An app's port, version, limits and names are in its Compose file instead.
- **Compose file**: an app's `compose.yml`, in `ansible/stacks/<app>/` or `config/stacks/<app>/` ([extending.md](./extending.md)).
- **Vault**: an encrypted file of secrets in `config/` ([config.md](./config.md#edit-a-secret)).
- **Host role**: a part of the host outside Docker (drives, Tailscale, backups), switched by one setting.
- **App**: a program you use, such as Immich or Gitea.
- **Stack**: one app as a Docker Compose folder (`compose.yml` and any files it needs), run by each host that lists it in `stacks` ([shipped](../ansible/stacks/README.md), [your own](./extending.md)).
- **Drive role**: what a drive is for: `fast`, `primary` or `backup` ([drives.md](./drives.md)).
- **Deploy**: one playbook run that makes each host match `config/` ([deploy.md](./deploy.md)).
- **Tailnet**: your Tailscale network, how you reach a host and its apps ([network.md](./network.md)).
- **Private domain**: the name Caddy serves a host's apps under, on the tailnet ([web-access.md](./web-access.md)).
- **Private name**: an app's `https://<name>.<private domain>` address.
- **Public hostname**: a name the internet reaches through a Cloudflare Tunnel ([web-access.md](./web-access.md#publish-a-public-hostname)).
- **Ansible user**: the account on the host that Ansible logs in as (`ansible_user` in the inventory). Backups run as it.
- **Behind the login**: said of an app that Caddy serves only to users Tinyauth has signed in and allowed ([login.md](./login.md)).

## The system

```mermaid
flowchart LR
  subgraph laptop [Laptop]
    repo["this repo: host roles, shipped stacks"]
    config["config/: inventory, settings, vaults, own stacks"]
  end
  laptop -- "just deploy: Ansible over SSH" --> host
  subgraph host [Each host]
    roles["host roles"] --> stacks["stacks: apps in Docker"]
    stacks --> drives[("drives: fast, primary, backup")]
    roles --> drives
  end
```

## The order of a deploy

`ansible/site.yml` runs on every host, in this order:

1. The checks: secrets, drives, and what every stack's Compose files say, read on the laptop. A mistake stops the deploy here.
2. The host roles: `storage`, `base`, `pi`, `zram`, `tailscale`, `encryption`, `connectivity_watchdog`, `backup`. On, a role sets its part up; off, it removes the files it wrote.
3. The stacks: those taken out of `stacks` are removed, then the listed ones are deployed in list order.

## The parts

Switches go in `config/host_vars/<host>/vars.yml`. What off removes: [deploy.md](./deploy.md#switch-a-part-off).

| Part | Switch | Default | Page |
|---|---|---|---|
| Base: packages, Docker, SSH keys | none | | [host.md](./host.md) |
| Terminal tools | `terminal_tools_enabled` | `true` | [host.md](./host.md) |
| Raspberry Pi tweaks | `pi_enabled` (`auto` or `false`) | `auto` | [host.md](./host.md) |
| zram swap | `zram_enabled` | `false` | [host.md](./host.md) |
| Drives | `storage_enabled` | `true` | [drives.md](./drives.md) |
| USB automount | `usb_automount_enabled` | `false` | [drives.md](./drives.md) |
| Tailscale | `tailscale_enabled` | `true` | [network.md](./network.md) |
| Wi-Fi power saving off | `wifi_powersave_off_enabled` | `false` | [network.md](./network.md) |
| Direct Ethernet link | `direct_link_enabled` | `false` | [network.md](./network.md) |
| Connectivity watchdog | `connectivity_watchdog_enabled` | `false` | [network.md](./network.md) |
| Encrypted folders | `encrypted_folders` (a list) | `[]` | [encryption.md](./encryption.md) |
| Backups | `backup_local_enabled`, `backup_cloud_enabled` | `false` | [backups.md](./backups.md) |
| Phone alerts | `system_alert_to`, `unlock_alert_to`, `scrutiny_alert_to` | `""` (off) | [alerts.md](./alerts.md) |
| Apps | `stacks` (a list) | `[]` | [ansible/stacks/README.md](../ansible/stacks/README.md) |
| App sign-in through Tinyauth | `copyparty_sso_enabled`, `gitea_sso_enabled`, `immich_sso_enabled` | `false` | [login.md](./login.md) |
| Who may open each app | `app_users` | `{}` (nobody) | [login.md](./login.md#decide-who-may-open-an-app) |

## Pick what you use

Every part works with the others off. Two hosts' `vars.yml`:

**Tailscale and backups only**, no stacks:

```yaml
pi_enabled: false   # on a Pi: leave the kernel command line alone
backup_local_enabled: true
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data, fstype: btrfs, roles: [fast, primary] }
  - { uuid: "2222-BBBB", mount: /mnt/backup, fstype: ext4, roles: [backup] }
```

**Dockge and Cloudflare:** your Compose stacks in Dockge, public names through the tunnel. Dockge has no port of its own, so Caddy and Tinyauth come too.

```yaml
stacks: [caddy, tinyauth, cloudflared, dockge]
app_users: {"*": [you]}   # who opens the apps behind the login
private_domain: pinas.example.com
cloudflared_ingress:
  - hostname: app.example.com
    service: "http://myapp:8080"   # an app on the `stacks` Docker network
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data, fstype: btrfs, roles: [fast, primary] }
```
