# Dockge

[Dockge](https://github.com/louislam/dockge) is a web page for making and running Compose stacks of your own on the server, without a deploy. It is at `https://dockge.<private domain>`, behind the Tinyauth login.

Anyone who can open Dockge can control every container on the server and read its files. Those are the people whom `app_users` names for `dockge` or under `"*"`, so [keep both lists short](../../../docs/login.md#decide-who-may-open-an-app). For the same reason, don't publish a port for it.

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on), open Dockge and create the first account.
2. Deploy `dockge` again. This switches Dockge's own login off, so that you only sign in with Tinyauth.

## Data

- **`<fast drive>/stacks`** has the stacks you make: a folder for each, with its `compose.yaml` and its data. The backup covers it. These stacks are yours. A deploy never changes them, and they keep running when you take `dockge` out of `stacks`.
- **`<fast drive>/appdata/dockge`** has Dockge's account and settings. The backup covers it.

If you make a stack with a database here, the backup copies the database's files while it runs, and such a copy may not work after a restore. Make an app with a database [a stack in `config/stacks`](../../../docs/apps.md) instead, where a script can [export the database first](../../../docs/apps-advanced.md#dump-a-database).

## Settings worth knowing

### Give a stack made in Dockge a name or a tile

This works for every Compose project that you run by hand on the server. Caddy reads the labels from the running container, so you don't need a deploy for the address.

**An app with its own login** joins the network `stacks`, with the [labels for that kind of app](../../../docs/apps.md#3-the-apps-own-login). Write the full address in place of `myapp.${DOMAIN}`, because `${DOMAIN}` is only filled in for apps that a deploy manages.

**An app behind the login** joins the network `tinyauth-apps`, and a label says who may open it:

```yaml
services:
  myapp:
    labels:
      caddy: myapp.pinas.example.com                 # must be under the server's private domain
      caddy.reverse_proxy: myapp:8080                # the service's name, and the port inside the container
      caddy.import: tinyauth_forwarder               # ask for the login first
      tinyauth.apps.myapp.users.allow: alice,bob     # who may open it; myapp is the first part of the address
networks:
  default:
    name: tinyauth-apps
    external: true
```

- Without the last label, the app is closed to everyone. You can also name the people in [`app_users`](../../../docs/login.md#decide-who-may-open-an-app), as `myapp: [alice, bob]`, and deploy `tinyauth`. If you do both, `app_users` counts and the label is ignored.
- Don't publish a port for the app. Nothing checks these stacks, and a port would let people skip the login page.
- All apps in `tinyauth-apps` can reach each other directly, without the login. If that is a problem for an app, make it [a stack in `config/stacks`](../../../docs/apps.md), which gets a network of its own.
- If people sign in to Tinyauth with GitHub or Google, the app needs another label for them. See [Tinyauth's access controls](https://tinyauth.app/docs/guides/access-controls/).

**A tile on Homepage:** add the [`homepage.*` labels](../../../docs/apps.md#give-it-a-homepage-tile), with the full address, and deploy `homepage`.

<details>
<summary>How Tinyauth reads the label</summary>

Tinyauth asks Docker for the container's labels through a second container, `tinyauth-socket-proxy`. That one only allows reading. It can read everything about every container, including the secrets in its environment, so only Tinyauth is on its network.

</details>

## If it breaks

### Dockge still shows its own login

Dockge has no account yet, or you haven't deployed it since you made one. Create the account, then deploy `dockge` again.
