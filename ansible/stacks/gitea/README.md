# Gitea

Git hosting with its own accounts and an optional Actions runner ([Gitea](https://about.gitea.com)), at `https://git.<each private domain>` and on a host port.

- **Where it lives** (address, ports, folders, runner, Tinyauth sign-in) is set in `vars.yml`; `just settings gitea` lists it.
- **How it behaves** is one of [Gitea's own options](#change-any-gitea-option), set in a `compose.override.yml`.
- **Who has an account** is kept in Gitea. Registration is off, so an admin [adds each user](#add-a-user).

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on). Without Caddy, set `gitea_root_url` too.
2. Open Gitea. On its one-time setup page, fill in **Administrator Account Settings** and install. Whoever does this first is the admin, so do it before you give Gitea a public name.

Optional:

- **Sign in with Tinyauth:** after step 2, set `gitea_sso_enabled: true`, with `gitea` after `tinyauth` in `stacks` ([login.md](../../../docs/login.md#let-an-app-sign-in-through-tinyauth)).
- **Actions runner:** put a runner registration token from Gitea in `vault_gitea_runner_token` and deploy. The runner holds the Docker socket, so a workflow can control every container on the host: let only people you trust push workflows.
- **A public name:** tunnel service `http://gitea:3000`, and `gitea_root_url` set to that name.

## Add a user

In Gitea, open **Site Administration → User Accounts → Create User Account**. Or on the host:

```bash
# -u git: run as Gitea's own user
# --random-password: print a password, which the user must change at the first login
docker exec -u git gitea gitea admin user create --username alice --email alice@example.com --random-password
```

To let them use "Sign in with Tinyauth" too, give them a [Tinyauth login](../../../docs/login.md#add-a-user-or-change-a-password).

## Stop a user creating repositories

Edit the user under **Site Administration → User Accounts**: set **Maximum Number of Repositories** to `0` and untick **May Create Organizations**, since an organization has its own limit. Admins are exempt.

These are [Gitea options](#change-any-gitea-option), not in the admin pages:

- **The default for everyone:** `GITEA__repository__MAX_CREATION_LIMIT` is the limit for each user and organization left at `-1`. `GITEA__admin__DISABLE_REGULAR_ORG_CREATION: "true"` lets only admins create organizations.
- **Forks** ignore the limit, and a fork of a public repository is public. `GITEA__repository__ALLOW_FORK_WITHOUT_MAXIMUM_LIMIT: "false"` makes them count.

## Change any Gitea option

Write an option from [Gitea's list](https://docs.gitea.com/administration/config-cheat-sheet) as `GITEA__<section>__<KEY>` in a [`compose.override.yml`](../../../docs/extending.md#change-a-shipped-stack), then deploy:

```yaml
# config/stacks/gitea/compose.override.yml
services:
  gitea:
    environment:
      GITEA__repository__FORCE_PRIVATE: "true"   # new repositories are private; only an admin can publish one
```

To undo it, set the option to its default and deploy, then delete the line. Gitea saves each option in its `app.ini`, so deleting the line alone changes nothing.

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
