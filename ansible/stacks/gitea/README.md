# Gitea

[Gitea](https://about.gitea.com) hosts your git repositories, with accounts of its own. It is at `https://git.<private domain>` and at `http://<server's address>:3000`. Git over SSH uses port 2222.

## Turn it on

1. If the server has no private domain, first [give Gitea its address](#settings-worth-knowing).
2. [Turn the stack on](../README.md#turn-a-stack-on).
3. Open Gitea. It shows a setup page once. Fill in **Administrator Account Settings** and install. **The first person to open that page becomes the admin**, so do this before you give Gitea a public name.

People can't register themselves. Create their accounts under **Site Administration → User Accounts**.

You can then add:

- [A "Sign in with Tinyauth" button](../../../docs/login.md#let-an-app-sign-in-through-tinyauth).
- Actions, which run tests and other workflows, with the [gitea-runner](../gitea-runner/README.md) stack.
- [A public name](../../../docs/web-access.md#publish-a-public-hostname). The `service` is `http://gitea:3000`. Also [change Gitea's address](#settings-worth-knowing) to that name.

## Settings worth knowing

Gitea uses one main address in links and clone URLs, and the "Sign in with Tinyauth" button works at that address only. To change it, for example to a public name, change these three lines of the [Compose file](../../../docs/apps.md#change-a-shipped-stack) together:

```yaml
      GITEA__server__ROOT_URL: https://git.example.com/
      GITEA__server__DOMAIN: git.example.com
      GITEA__server__SSH_DOMAIN: git.${DOMAIN}     # for git over SSH, which a Cloudflare tunnel doesn't carry: a name that leads to the server itself
```

On a server without a private domain, use its own address in all three, with the port in the first, such as `http://pinas:3000/`.

If you use the button, deploy `tinyauth` and `gitea` together after this, so that Tinyauth accepts the new address.

## Change any Gitea option

Take an option from [Gitea's list](https://docs.gitea.com/administration/config-cheat-sheet) and write it as `GITEA__<section>__<KEY>`. Then deploy `gitea`.

```yaml
# config/stacks/gitea/compose.override.yml
services:
  gitea:
    environment:
      GITEA__repository__FORCE_PRIVATE: "true"   # new repositories are private
```

Gitea saves each option in its own `app.ini`, so it stays set after you delete the line. To undo an option, first set it to Gitea's default and deploy. Then delete the line.

## Stop a user creating repositories

Edit the user under **Site Administration → User Accounts**. Set **Maximum Number of Repositories** to `0`, and untick **May Create Organizations**, because an organization has a limit of its own.

The user can still fork, and a fork of a public repository is public. To stop that, set this [option](#change-any-gitea-option):

```yaml
# config/stacks/gitea/compose.override.yml
services:
  gitea:
    environment:
      GITEA__repository__ALLOW_FORK_WITHOUT_MAXIMUM_LIMIT: "false"
```

## Data

Everything is in `<fast drive>/appdata/gitea/data`, and the backup covers it. A copy of a running database can be broken, so each backup also has an export of all of it, `gitea-dump-*.zip`. [Restore](../../../docs/recover.md#gitea) from that one.

The backup leaves out Gitea's SSH host keys. After a restore Gitea makes new ones, and git then warns once that the server's key changed.

## If it breaks

### Gitea's log says `permission denied` on its data

Gitea's files must belong to the user and group with number 1000. After a restore they belong to the Ansible user, which may have another number. Give them back to Gitea, on the server:

```bash
docker stop gitea
sudo chown -R 1000:1000 /mnt/fast/appdata/gitea/data   # -R: also everything inside
docker start gitea
```
