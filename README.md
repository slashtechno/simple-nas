# Simple NAS

Turn a Raspberry Pi, or any machine that runs Debian or Ubuntu, into a home server. You choose the apps, such as Immich or Gitea, and they run in Docker with their data on your own drives. Backups, encryption, private `https://` names and a login page are included, and you can use only the parts you want.

You keep the settings in a folder on your laptop, and one command applies them to your servers. It uses [Ansible](https://docs.ansible.com/), but you don't need to know that to add or change an app. It runs on arm64 (tested on a Raspberry Pi 4 and 5) and on x64.

## Start here

1. **[Set up a server](./docs/setup.md)**, step by step.
2. **[Read about everyday use](./docs/everyday-use.md)**, about 10 minutes. It is the only page to read from start to end. It explains how the system works, how to change something and what to do when it breaks, and it links to every other task.

If something is broken, search [troubleshooting.md](./docs/troubleshooting.md) for the message. If you lost data, a drive or a server, go to [recover.md](./docs/recover.md).

## Docs

These are for looking things up when you need them.

| Page | What it is for |
|---|---|
| **Start** | |
| [setup.md](./docs/setup.md) | From a new clone to a running server, and adding a second server |
| [everyday-use.md](./docs/everyday-use.md) | How it works, changing something, finding a fault, and where each task is |
| **Settings and deploys** | |
| [config.md](./docs/config.md) | Settings, secrets, and the switch for every part |
| [deploy.md](./docs/deploy.md) | Deploying, updating, switching things off |
| **Apps** | |
| [apps.md](./docs/apps.md) | Adding or changing an app |
| [apps-advanced.md](./docs/apps-advanced.md) | Database dumps, config files, building from source, extra steps in a deploy |
| [The shipped apps](./ansible/stacks/README.md) | What each app needs, with its own notes |
| **Access** | |
| [web-access.md](./docs/web-access.md) | Private and public web addresses |
| [login.md](./docs/login.md) | People, the login page, two-factor codes |
| [network.md](./docs/network.md) | Tailscale, Wi-Fi, a direct cable |
| **Server and drives** | |
| [host.md](./docs/host.md) | SSH keys, logs, memory |
| [drives.md](./docs/drives.md) | Adding, moving and replacing drives |
| [drive-health.md](./docs/drive-health.md) | Damaged files and failing drives |
| [encryption.md](./docs/encryption.md) | Encrypted folders, and unlocking them |
| **Backups and problems** | |
| [backups.md](./docs/backups.md) | Local and cloud backups |
| [recover.md](./docs/recover.md) | Getting data, a drive, a server or a laptop back |
| [alerts.md](./docs/alerts.md) | Messages on your phone |
| [troubleshooting.md](./docs/troubleshooting.md) | From an error message to its fix |
| **The code** | |
| [changing-the-code.md](./docs/changing-the-code.md) | Ansible, the Python files, new roles, the checks |

[TODO.md](./TODO.md) lists work that waits for time or hardware. [AGENTS.md](./AGENTS.md) holds rules for AI agents.
