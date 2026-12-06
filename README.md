# Simple NAS

Ansible playbooks that turn a Raspberry Pi, or any Debian-family machine, into a home server. Its Docker services keep their data on the plugged-in drives.

Runs on arm64 (tested on Raspberry Pi 4 and 5) and on x64, the 64-bit Intel/AMD PCs (a mini PC, an old laptop). Every pinned image has both builds. `just platforms` checks that after a version change.

**New here?** Read [docs/overview.md](./docs/overview.md) for how the parts fit together, then [docs/setup.md](./docs/setup.md) takes a fresh clone to a working server.

A laptop holds the settings (`config/`); a deploy makes each host match them. Each host switches on the host parts it wants and lists the apps it runs (`stacks: [caddy, tinyauth, immich]`). The shipped apps: [ansible/stacks/README.md](./ansible/stacks/README.md). Your own apps go in `config/stacks/`.

## Docs

In learning order. Each page explains one part, then its tasks, then what goes wrong with it.

| Page | Part | Code it covers |
|---|---|---|
| [overview.md](./docs/overview.md) | The vocabulary, the whole system, and every switch | `ansible/site.yml`, each role's `defaults/main.yml` |
| [setup.md](./docs/setup.md) | Steps from a fresh clone to a working host | `ansible/tools/setup.py`, `config.example/` |
| [config.md](./docs/config.md) | `config/` on your laptops: settings, secrets, sync, git | `config/`, `ansible/tools/sync.py`, `ansible/tools/edit.py` |
| [deploy.md](./docs/deploy.md) | Deploying, the `just` commands, updates, switching parts off | `justfile`, `ansible/roles/stacks/tasks/` |
| [web-access.md](./docs/web-access.md) | How a request reaches an app: Caddy names, the Cloudflare tunnel | `ansible/stacks/caddy/`, `ansible/stacks/cloudflared/` |
| [login.md](./docs/login.md) | Who can sign in: Tinyauth users, two-factor codes, OIDC | `ansible/stacks/tinyauth/` |
| [network.md](./docs/network.md) | Reaching the host: LAN, Tailscale, direct link, Wi-Fi, watchdog | `ansible/roles/tailscale/`, `ansible/roles/connectivity_watchdog/`, `ansible/roles/base/tasks/network.yml` |
| [host.md](./docs/host.md) | The base system: SSH keys, logs, terminal tools, memory, swap, Pi tweaks | `ansible/roles/base/`, `ansible/roles/pi/`, `ansible/roles/zram/` |
| [drives.md](./docs/drives.md) | The `drives` list, drive roles, adding, replacing and moving drives | `ansible/roles/storage/` |
| [drive-health.md](./docs/drive-health.md) | How drive damage is found and repaired: disk check, btrfs, SMART | `ansible/roles/base/files/disk-check.sh`, `ansible/stacks/scrutiny/` |
| [backups.md](./docs/backups.md) | Local and cloud backups, what they cover, status | `ansible/roles/backup/`, `ansible/stacks/backups/` |
| [recover.md](./docs/recover.md) | Steps to get back what was lost: files, a database, a drive, a host | `ansible/roles/backup/files/` |
| [encryption.md](./docs/encryption.md) | Encrypted folders, unlocking after a boot, the unlock page | `ansible/roles/encryption/`, `ansible/stacks/unlock-page/` |
| [alerts.md](./docs/alerts.md) | Phone alerts through ntfy, and what sends them | `ansible/roles/base/tasks/alerts.yml`, `ansible/stacks/ntfy/` |
| [troubleshooting.md](./docs/troubleshooting.md) | An index from what you see to the page that fixes it | |
| [extending.md](./docs/extending.md) | Your own apps and roles | `config.example/stacks/example/` |

[TODO.md](./TODO.md) is the owner's list of work waiting on time or hardware. [AGENTS.md](./AGENTS.md) holds rules for AI agents, not humans.

`ansible/` holds the playbooks, host roles (`roles/`), shipped stacks (`stacks/`), tools and tests; `config.example/` is a
commented example of the gitignored `config/`. CI runs `just check` on every push (`.github/workflows/`). Plans for
unfinished work are in `plans/`, each deleted when its work is done.
