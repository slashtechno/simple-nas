# Gitea

[Gitea](https://about.gitea.com) hosts your git repositories, with a web page and accounts of its own. It is at `https://git.<private domain>` and at `http://<server's address>:3000`. Git over SSH uses port 2222.

Accounts and repositories are managed in Gitea itself. Its address, ports, folders and [other options](#change-any-gitea-option) are in its [`compose.yml`](compose.yml).

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on). If the server has no private domain, first [give Gitea its address](#settings-worth-knowing).
2. Open Gitea. It shows a setup page once. Fill in **Administrator Account Settings** and install.

The first person to open that page becomes the admin, so do this before you give Gitea a public name.

You can then add:

- **A "Sign in with Tinyauth" button.** Set `gitea_sso_enabled: true` after step 2 ([steps](../../../docs/login.md#let-an-app-sign-in-through-tinyauth)). `gitea` must come after `tinyauth` in `stacks`.
- **Actions**, which run tests and other workflows, with the [gitea-runner](../gitea-runner/README.md) stack.
- **[A public name](../../../docs/web-access.md#publish-a-public-hostname).** The `service` is `http://gitea:3000`. Also [change Gitea's address](#settings-worth-knowing) to that name.

## Add a user

People can't register themselves. As an admin, open **Site Administration → User Accounts → Create User Account**. You can also do it on the server:

```bash
# -u git: run as Gitea's own user
# --random-password: print a password, which the user must change at the first login
docker exec -u git gitea gitea admin user create --username alice --email alice@example.com --random-password
```

To let them use the "Sign in with Tinyauth" button too, give them a [Tinyauth login](../../../docs/login.md#add-a-user-or-change-a-password).

## Stop a user creating repositories

Edit the user under **Site Administration → User Accounts**. Set **Maximum Number of Repositories** to `0`, and untick **May Create Organizations**, because an organization has a limit of its own. Neither applies to admins.

To set this for everyone, use these [options](#change-any-gitea-option), which are not on the admin pages:

- `GITEA__repository__MAX_CREATION_LIMIT` is the limit for every user and organization whose own limit is `-1`.
- `GITEA__admin__DISABLE_REGULAR_ORG_CREATION: "true"` lets only admins create organizations.
- `GITEA__repository__ALLOW_FORK_WITHOUT_MAXIMUM_LIMIT: "false"` makes forks count towards the limit. Without it, a user with a limit of 0 can still fork, and a fork of a public repository is public.

## Change any Gitea option

Take an option from [Gitea's list](https://docs.gitea.com/administration/config-cheat-sheet) and write it as `GITEA__<section>__<KEY>` under `environment:` in the [Compose file](../../../docs/apps.md#change-a-shipped-stack). Then deploy `gitea`:

```yaml
# ansible/stacks/gitea/compose.yml
services:
  gitea:
    environment:
      GITEA__repository__FORCE_PRIVATE: "true"   # new repositories are private; only an admin can publish one
```

Gitea saves each option in its own `app.ini`, so it stays set after you delete the line. To undo an option, first set it to Gitea's default and deploy. Then delete the line.

## Data

`<fast drive>/appdata/gitea/data` has the repositories, the settings and the database. The backup covers it. Before each backup, Gitea also makes an export of all of it (`gitea-dump-*.zip`), because a copy of a running database can be broken. [recover.md](../../../docs/recover.md#gitea) shows how to restore one.

The backup leaves out Gitea's SSH host keys. After a restore Gitea makes new ones, and git then warns once that the server's key changed.

## Settings worth knowing

Gitea has one main address. It uses that in links, in clone URLs and for the "Sign in with Tinyauth" button, which works at that address only. Signing in with a password works at every address.

To change the address, for example to a public name, change these three lines of `compose.yml` together:

```yaml
      GITEA__server__ROOT_URL: https://git.example.com/
      GITEA__server__DOMAIN: git.example.com
      GITEA__server__SSH_DOMAIN: git.${DOMAIN}     # for git over SSH, which a Cloudflare tunnel doesn't carry: a name that leads to the server itself
```

On a server without a private domain, use its own address in all three, with the port in the first, such as `http://pinas:3000/`.

If you use the button, deploy `tinyauth` and `gitea` together after this, so that Tinyauth accepts the new address.

## If it breaks

### Gitea's log says `permission denied` on its data

Gitea runs as the user and group with number 1000, and its files must belong to them. After a restore they belong to the Ansible user, which may have another number (`id` shows it). Give the files back to Gitea, on the server:

```bash
docker stop gitea
sudo chown -R 1000:1000 /mnt/fast/appdata/gitea/data   # -R: also everything inside
docker start gitea
```
