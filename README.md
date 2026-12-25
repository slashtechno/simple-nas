# Simple NAS

Turn a Raspberry Pi, or any machine that runs Debian or Ubuntu, into a home server. You choose the apps, such as Immich or Gitea, and they run in Docker with their data on your own drives. Backups, encryption, private `https://` names and a login page are included, and you can use only the parts you want.

You keep the settings in a folder on your laptop, and one command applies them to your servers. Under the hood that is [Ansible](https://docs.ansible.com/), but you don't need to know it to add or change an app.

It runs on arm64 (tested on a Raspberry Pi 4 and 5) and on x64, such as a mini PC or an old laptop.

## Start here

- **See what it can do, and what each part is called:** [overview.md](./docs/overview.md)
- **Set up a server:** [setup.md](./docs/setup.md)
- **Add or change an app:** [apps.md](./docs/apps.md), and [the apps that come with it](./ansible/stacks/README.md)
- **Understand what a deploy does:** [how-it-works.md](./docs/how-it-works.md)
- **Fix a problem:** [troubleshooting.md](./docs/troubleshooting.md)

The commands you use most:

```bash
just check-config                   # look for mistakes in your settings, without touching a server
just preview dozzle --limit pinas   # show what a deploy of one app would change on one server
just deploy dozzle --limit pinas    # apply it
just facts dozzle                   # show who can open an app, its ports and its data folders
just                                # list every command
```

## Docs

In a good order for learning. Each page explains one part, how to do things with it, and what can go wrong. [Where the code is](./docs/how-it-works.md#where-the-code-is) lists the folders.

| Page | What it covers |
|---|---|
| [overview.md](./docs/overview.md) | The vocabulary, and every switch |
| [setup.md](./docs/setup.md) | From a fresh clone to a working server |
| [apps.md](./docs/apps.md) | Adding an app, changing one |
| [how-it-works.md](./docs/how-it-works.md) | What a deploy does, for people new to Ansible |
| [config.md](./docs/config.md) | Your settings and secrets, and keeping them in git |
| [deploy.md](./docs/deploy.md) | Deploying, updating, switching things off |
| [web-access.md](./docs/web-access.md) | Private names, the Cloudflare tunnel |
| [login.md](./docs/login.md) | Users, the login page, two-factor codes, single sign-on |
| [network.md](./docs/network.md) | Tailscale, direct link, Wi-Fi, watchdog |
| [host.md](./docs/host.md) | SSH keys, logs, terminal tools, memory |
| [drives.md](./docs/drives.md) | Adding, moving and replacing drives |
| [drive-health.md](./docs/drive-health.md) | Finding and repairing damage on a drive |
| [backups.md](./docs/backups.md) | Local and cloud backups |
| [recover.md](./docs/recover.md) | Getting back a file, a database, a drive or a server |
| [encryption.md](./docs/encryption.md) | Encrypted folders, and unlocking them after a boot |
| [alerts.md](./docs/alerts.md) | Alerts on your phone, through ntfy |
| [troubleshooting.md](./docs/troubleshooting.md) | From an error message to the page that fixes it |
| [extending.md](./docs/extending.md) | Database dumps, extra steps for an app, new host roles |

[TODO.md](./TODO.md) lists work that waits for time or hardware. [AGENTS.md](./AGENTS.md) holds rules for AI agents.
