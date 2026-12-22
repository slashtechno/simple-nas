# Gitea

Git hosting with its own accounts and an optional Actions runner ([Gitea](https://about.gitea.com)), at `https://git.<each private domain>` and on a host port.

## Turn it on

[Turn the stack on](../README.md#turn-a-stack-on), then open Gitea. Registration is off, so the accounts are the ones an admin makes. It runs without Caddy too: then set `gitea_root_url`.

Optional:

- **Actions runner:** put a runner registration token from Gitea in `vault_gitea_runner_token` and deploy. Empty runs no runner. The runner holds the Docker socket, so a workflow can control every container on the host: let only people you trust push workflows.
- **Sign in with Tinyauth:** `gitea_sso_enabled: true`, with `gitea` after `tinyauth` in `stacks` ([login.md](../../../docs/login.md#let-an-app-sign-in-through-tinyauth)). The Tinyauth client id is the stack's name, `gitea`: changing it orphans every linked account.
- **A public name:** tunnel service `http://gitea:3000`, and `gitea_root_url` set to that name.

## Data

- `gitea_data_dir` (fast drive): repositories, settings and the SQLite database. The backup covers it, and `dump.sh` runs `gitea dump` before each backup for a consistent copy (`gitea-dump-*.zip`).
- `gitea_runner_data_dir` (fast drive): the runner's registration. The backup covers it.
- The SSH host keys are left out. Gitea makes new ones after a restore, and SSH clients warn once.

## Settings worth knowing

- `gitea_root_url`: the one address Gitea puts in links, clone URLs and its Tinyauth sign-in. The Tinyauth sign-in works on this name only; the password login works on every name.
- `gitea_ssh_domain`: the host name in SSH clone URLs. Set it when the web name does not point at the host itself: a Cloudflare tunnel carries only HTTP.

## If it breaks

### Gitea's log says `permission denied` on its data

Gitea runs as uid and gid 1000, and its data folders belong to the Ansible user, so that user must be uid and gid 1000 (`id` shows them).
