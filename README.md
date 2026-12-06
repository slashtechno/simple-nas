# Simple NAS

Ansible playbooks that turn a Raspberry Pi, or any Debian-family machine, into a home server. Its Docker services keep their data on the plugged-in drives.

Runs on arm64 (tested on Raspberry Pi 4 and 5) and on x64, the 64-bit Intel/AMD PCs (a mini PC, an old laptop). Every pinned image has both builds. `just platforms` in `ansible/` checks that after a version change.

**New here?** [docs/setup.md](./docs/setup.md) takes a fresh clone to a complete server.

Each host lists the apps it runs (`stacks: [caddy, tinyauth, immich]`) and switches on only the host parts it wants
([docs/setup.md](./docs/setup.md#pick-what-you-use)). The shipped apps: [ansible/stacks/README.md](./ansible/stacks/README.md).
Your own apps go in `config/stacks/`: [docs/extending.md](./docs/extending.md).

```
A host
├─ root drive      (OS)
├─ fast drive      (databases, configs)
├─ primary drive   (photos, files)     the fast and primary roles can share one drive
└─ backup drive    (restic repo, dumps, logs)

Internet → Cloudflare Tunnel (public names come from cloudflared_ingress)
  └─ photos.example.com          → an app on the host
Tailscale → Caddy (names come from container labels)
  └─ <app>.<host>.example.com    → apps behind the Tinyauth login
```

<details>
<summary>Only two drives? That works: one for data, one for backups.</summary>

A drive can fill several roles, so two are enough (`[fast, primary]` and `[backup]`). The layouts are in [docs/drives.md](./docs/drives.md#examples).

</details>

## Docs

| | |
|---|---|
| [docs/setup.md](./docs/setup.md) | A fresh clone to a complete server; pick what you use; memory, swap and network options |
| [docs/operate.md](./docs/operate.md) | The `just` commands, settings, secrets and syncing `config/`, alerts, updates, stopping a stack |
| [docs/backups.md](./docs/backups.md) | What is backed up where, restores, checking backups |
| [docs/drives.md](./docs/drives.md) | Drive roles; add, replace or move a drive; drive wear |
| [docs/encryption.md](./docs/encryption.md) | Encrypted folders: set up, unlock after a boot, lock, the unlock page |
| [docs/web-and-login.md](./docs/web-and-login.md) | Web names and HTTPS, public names through Cloudflare, Tinyauth logins |
| [docs/troubleshooting.md](./docs/troubleshooting.md) | A host off the network, a drive missing, a failed deploy |
| [docs/extending.md](./docs/extending.md) | Add an app or a role of your own |
| [TODO.md](./TODO.md) | The owner's list of work waiting on time or hardware |
| [AGENTS.md](./AGENTS.md) | Rules for AI agents (not for humans) |

`ansible/` holds the playbooks, host roles (`roles/`), shipped stacks (`stacks/`), tools and tests; `config.example/` is a
commented example of the gitignored `config/`. CI runs `just check` on every push (`.github/workflows/`). Plans for
unfinished work are in `plans/`, each deleted when its work is done.
