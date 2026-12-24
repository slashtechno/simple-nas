# Gitea

Git hosting with its own accounts ([Gitea](https://about.gitea.com)), at `https://git.<private domain>` and on a host port.

- **Where it lives** (address, ports, folders) and **how it behaves** ([Gitea's own options](#change-any-gitea-option)) are in its [`compose.yml`](compose.yml).
- **Who has an account** is kept in Gitea. Registration is off, so an admin [adds each user](#add-a-user).

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on). On a host without a private domain, give it its [address](#settings-worth-knowing) too.
2. Open Gitea. On its one-time setup page, fill in **Administrator Account Settings** and install. Whoever does this first is the admin, so do it before you give Gitea a public name.

Optional:

- **Sign in with Tinyauth:** after step 2, set `gitea_sso_enabled: true`, with `gitea` after `tinyauth` in `stacks` ([login.md](../../../docs/login.md#let-an-app-sign-in-through-tinyauth)).
- **Actions runner:** the [gitea-runner](../gitea-runner/README.md) stack.
- **A public name:** tunnel service `http://gitea:3000`, and [its address](#settings-worth-knowing) set to that name.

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

Write an option from [Gitea's list](https://docs.gitea.com/administration/config-cheat-sheet) as `GITEA__<section>__<KEY>` under `environment:` in [`compose.yml`](../../../docs/extending.md#change-a-shipped-stack), then deploy:

```yaml
# ansible/stacks/gitea/compose.yml
services:
  gitea:
    environment:
      GITEA__repository__FORCE_PRIVATE: "true"   # new repositories are private; only an admin can publish one
```

To undo it, set the option to its default and deploy, then delete the line. Gitea saves each option in its `app.ini`, so deleting the line alone changes nothing.

## Data

- `<fast drive>/appdata/gitea/data`: repositories, settings and the SQLite database. The backup covers it, and `dump.sh` runs `gitea dump` before each backup for a consistent copy (`gitea-dump-*.zip`).
- The SSH host keys are left out. Gitea makes new ones after a restore, and SSH clients warn once.

## Settings worth knowing

Gitea has one address, which it puts in links, clone URLs and its Tinyauth sign-in. The Tinyauth sign-in works on this name only; the password login works on every name. To change it, change these lines of `compose.yml` together, here for a public name:

```yaml
      GITEA__server__ROOT_URL: https://git.example.com/
      GITEA__server__DOMAIN: git.example.com
      GITEA__server__SSH_DOMAIN: git.${DOMAIN}     # a name that points at the host itself: a Cloudflare tunnel carries only HTTP
```

## If it breaks

### Gitea's log says `permission denied` on its data

Gitea runs as uid and gid 1000, and its data folders belong to the Ansible user, so that user must be uid and gid 1000 (`id` shows them).
