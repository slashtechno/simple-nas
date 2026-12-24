# Simple NAS

Ansible playbooks that turn a Raspberry Pi, or any Debian-family machine, into a home server. Its apps run in Docker and keep their data on the plugged-in drives.

Runs on arm64 (tested on Raspberry Pi 4 and 5) and on x64 (a mini PC, an old laptop); `just platforms` checks every pinned image has both builds.

## Start here

- **The parts and their switches:** [overview.md](./docs/overview.md)
- **A new server:** [setup.md](./docs/setup.md)
- **Your apps:** [apps.md](./docs/apps.md)
- **What a deploy does, if Ansible is new to you:** [how-it-works.md](./docs/how-it-works.md)
- **Something is broken:** [troubleshooting.md](./docs/troubleshooting.md)

The commands you use most:

```bash
just deploy dozzle --limit pinas    # apply your changes to one app, on one host
just preview dozzle --limit pinas   # show what that would change
just check-config                   # find mistakes without reaching a host
just facts dozzle                   # who can open an app, its ports and its data folders
just                                # list every command
```

A laptop holds the settings (`config/`); a deploy makes each host match them. Each host switches on the parts it wants and lists its apps (`stacks: [caddy, tinyauth, immich]`): [shipped ones](./ansible/stacks/README.md), or your own in `config/stacks/`.

## Docs

In learning order. Each page explains one part, then its tasks, then what goes wrong.

| Page | Part | Code it covers (`roles/` and `stacks/` are in `ansible/`) |
|---|---|---|
| [overview.md](./docs/overview.md) | The vocabulary, the system, every switch | each role's `defaults/` |
| [setup.md](./docs/setup.md) | A fresh clone to a working host | `ansible/tools/setup.py`, `config.example/` |
| [apps.md](./docs/apps.md) | Adding an app, changing a shipped one | `config.example/stacks/example/`, `ansible/stacks/` |
| [how-it-works.md](./docs/how-it-works.md) | What a deploy does, for people new to Ansible | `ansible/site.yml`, `ansible/filter_plugins/` |
| [config.md](./docs/config.md) | `config/` on your laptops: settings, secrets, its git repository | `ansible/tools/edit.py` |
| [deploy.md](./docs/deploy.md) | Deploying, the `just` commands, updates, switching parts off | `justfile`, `ansible/roles/stacks/tasks/` |
| [web-access.md](./docs/web-access.md) | Private names, the Cloudflare tunnel | `ansible/stacks/caddy/`, `ansible/stacks/cloudflared/` |
| [login.md](./docs/login.md) | Every login (`vault_users`), the login page, two-factor codes, OIDC | `ansible/stacks/tinyauth/` |
| [network.md](./docs/network.md) | Tailscale, direct link, Wi-Fi, watchdog | `roles/tailscale/`, `roles/connectivity_watchdog/`, `roles/base/tasks/network.yml` |
| [host.md](./docs/host.md) | SSH keys, logs, terminal tools, memory, swap, Pi tweaks | `roles/base/`, `roles/pi/`, `roles/zram/` |
| [drives.md](./docs/drives.md) | The `drives` list, drive roles, adding and moving drives | `roles/storage/` |
| [drive-health.md](./docs/drive-health.md) | Finding and repairing drive damage: disk check, btrfs, SMART | `roles/base/templates/disk-check.sh.j2`, `stacks/scrutiny/` |
| [backups.md](./docs/backups.md) | Local and cloud backups, what they cover, status | `roles/backup/`, `stacks/backups/` |
| [recover.md](./docs/recover.md) | Getting back files, a database, a drive, a host | `roles/backup/files/` |
| [encryption.md](./docs/encryption.md) | Encrypted folders, unlocking after a boot, the unlock page | `roles/encryption/`, `stacks/unlock-page/` |
| [alerts.md](./docs/alerts.md) | Phone alerts through ntfy | `roles/base/tasks/alerts.yml`, `stacks/ntfy/` |
| [troubleshooting.md](./docs/troubleshooting.md) | From what you see to the page that fixes it |  |
| [extending.md](./docs/extending.md) | Database dumps, config files, extra steps, host roles | `roles/stacks/` |

`ansible/` holds the playbooks, host roles, shipped stacks, tools and tests; `config.example/` is a commented example of the gitignored `config/`. CI runs `just check` on every push.

[TODO.md](./TODO.md) lists work waiting on time or hardware. [AGENTS.md](./AGENTS.md) holds rules for AI agents.
