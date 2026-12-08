# Simple NAS

Ansible playbooks that turn a Raspberry Pi, or any Debian-family machine, into a home server. Its Docker services keep their data on the plugged-in drives.

Runs on arm64 (tested on Raspberry Pi 4 and 5) and on x64 (a mini PC, an old laptop); `just platforms` checks every pinned image has both builds.

**New here?** [docs/overview.md](./docs/overview.md) shows how the parts fit together; [docs/setup.md](./docs/setup.md) takes a fresh clone to a working server.

A laptop holds the settings (`config/`); a deploy makes each host match them. Each host switches on the parts it wants and lists its apps (`stacks: [caddy, tinyauth, immich]`): [shipped ones](./ansible/stacks/README.md), or your own in `config/stacks/`.

## Docs

In learning order. Each page explains one part, then its tasks, then what goes wrong.

| Page | Part | Code it covers (`roles/` and `stacks/` are in `ansible/`) |
|---|---|---|
| [overview.md](./docs/overview.md) | The vocabulary, the system, every switch | `ansible/site.yml`, each role's `defaults/` |
| [setup.md](./docs/setup.md) | A fresh clone to a working host | `ansible/tools/setup.py`, `config.example/` |
| [config.md](./docs/config.md) | `config/` on your laptops: settings, secrets, sync, git | `ansible/tools/sync.py`, `ansible/tools/edit.py` |
| [deploy.md](./docs/deploy.md) | Deploying, the `just` commands, updates, switching parts off | `justfile`, `ansible/roles/stacks/tasks/` |
| [web-access.md](./docs/web-access.md) | Caddy names, the Cloudflare tunnel | `ansible/stacks/caddy/`, `ansible/stacks/cloudflared/`, `roles/cloudflare_zone_records/` |
| [login.md](./docs/login.md) | Tinyauth users, two-factor codes, OIDC | `ansible/stacks/tinyauth/` |
| [network.md](./docs/network.md) | Tailscale, direct link, Wi-Fi, watchdog | `roles/tailscale/`, `roles/connectivity_watchdog/`, `roles/base/tasks/network.yml` |
| [host.md](./docs/host.md) | SSH keys, logs, terminal tools, memory, swap, Pi tweaks | `roles/base/`, `roles/pi/`, `roles/zram/` |
| [drives.md](./docs/drives.md) | The `drives` list, drive roles, adding and moving drives | `roles/storage/` |
| [drive-health.md](./docs/drive-health.md) | Finding and repairing drive damage: disk check, btrfs, SMART | `roles/base/templates/disk-check.sh.j2`, `stacks/scrutiny/` |
| [backups.md](./docs/backups.md) | Local and cloud backups, what they cover, status | `roles/backup/`, `stacks/backups/` |
| [recover.md](./docs/recover.md) | Getting back files, a database, a drive, a host | `roles/backup/files/` |
| [encryption.md](./docs/encryption.md) | Encrypted folders, unlocking after a boot, the unlock page | `roles/encryption/`, `stacks/unlock-page/` |
| [alerts.md](./docs/alerts.md) | Phone alerts through ntfy | `roles/base/tasks/alerts.yml`, `stacks/ntfy/` |
| [troubleshooting.md](./docs/troubleshooting.md) | From what you see to the page that fixes it |  |
| [extending.md](./docs/extending.md) | Your own apps and roles | `config.example/stacks/example/`, `roles/stacks/` |

`ansible/` holds the playbooks, host roles, shipped stacks, tools and tests; `config.example/` is a commented example of the gitignored `config/`. CI runs `just check` on every push.

[TODO.md](./TODO.md) lists work waiting on time or hardware. [AGENTS.md](./AGENTS.md) holds rules for AI agents.
