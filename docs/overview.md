# Overview

## Vocabulary

- **Laptop**: where you run `just`; nothing is edited on a host.
- **Host**: a Debian-family machine that Ansible manages over SSH.
- **`config/`**: the folder on the laptop with your inventory, settings, secrets and own stacks ([config.md](./config.md)).
- **Setting**: a named value with a default, overridden in `config/` ([config.md](./config.md#find-or-change-a-setting)).
- **Vault**: an encrypted file of secrets in `config/` ([config.md](./config.md#edit-a-secret)).
- **Host role**: a part of the host outside Docker (drives, Tailscale, backups), switched by one setting.
- **Stack**: one app as a Docker Compose folder, run by each host that lists it in `stacks` ([shipped stacks](../ansible/stacks/README.md), [your own](./extending.md)).
- **Drive role**: what a drive is for, one of `fast`, `primary` and `backup` ([drives.md](./drives.md)).
- **Deploy**: one playbook run, which makes each host match `config/` ([deploy.md](./deploy.md)).
- **Tailnet**: your Tailscale network, the way to reach a host and its apps ([network.md](./network.md)).
- **Private domain**: the name Caddy serves a host's apps under, on the tailnet ([web-access.md](./web-access.md)).
- **Public hostname**: a name the internet reaches through a Cloudflare Tunnel ([web-access.md](./web-access.md)).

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

1. The host roles: `storage`, `base`, `pi`, `zram`, `tailscale`, `encryption`, `connectivity_watchdog`, `backup`. On, a role sets its part up; off, it removes the files it wrote.
2. The stacks: those taken out of `stacks` are removed, then those in it are deployed in list order.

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
| Apps | `stacks` (a list) | `[]` | [ansible/stacks/README.md](../ansible/stacks/README.md) |
| App sign-in through Tinyauth | `copyparty_sso_enabled`, `gitea_sso_enabled`, `immich_sso_enabled` | `false` | [login.md](./login.md) |

Every part works with the others off. Two examples:

**Tailscale and backups only:** drives, remote access and a daily backup; no stacks.

```yaml
pi_enabled: false   # on a Pi: leave the kernel command line alone
backup_local_enabled: true
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data, roles: [fast, primary] }
  - { uuid: "2222-BBBB", mount: /mnt/backup, roles: [backup] }
```

**Dockge and Cloudflare:** your Compose stacks in Dockge, public names through the tunnel. Dockge has no port of its own, so Caddy and Tinyauth come too.

```yaml
stacks: [caddy, tinyauth, cloudflared, dockge]
caddy_private_domains: [pinas.example.com]
cloudflared_ingress:
  - hostname: app.example.com
    service: "http://myapp:8080"   # an app on the `services` Docker network
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data, roles: [fast, primary] }
```
