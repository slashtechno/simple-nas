# Dockge

[Dockge](https://github.com/louislam/dockge) is a web page for making and running Compose stacks of your own on the server, without a deploy. It is at `https://dockge.<private domain>`.

**Anyone who can open Dockge can control every container on the server and read its files.** Those are the people whom [`app_users`](../../../docs/login.md#decide-who-may-open-an-app) names for `dockge` or under `"*"`, so keep both lists short.

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on), open Dockge and create the first account.
2. Deploy `dockge` again. This switches Dockge's own login off, so that you only sign in with Tinyauth.

## Data

The stacks you make are in `<fast drive>/stacks`, a folder for each, with its `compose.yaml` and its data. A deploy never changes them, and they keep running when you take `dockge` out of `stacks`. Dockge's account and settings are in `<fast drive>/appdata/dockge`. The backup covers both.

The backup copies a database in these stacks while it runs, and such a copy may not work after a restore. Make an app with a database [a stack in `config/stacks`](../../../docs/apps.md#add-a-stack) instead, where a script can [export the database first](../../../docs/backups.md#dump-a-database).

## Give a stack made in Dockge a name or a tile

This works for every Compose project that you run by hand on the server. Caddy reads the labels from the running container, so the address needs no deploy. Write addresses in full, because `${DOMAIN}` is only filled in for apps that a deploy manages.

**If the app has its own login**, these lines give it an address:

```yaml
services:
  myapp:
    labels:
      caddy: myapp.pinas.example.com                 # must be under the server's private domain
      caddy.import: strip_login_cookie               # don't pass your Tinyauth session on to the app
      caddy.reverse_proxy: myapp:8080                # the service's name, and the port inside the container
networks:
  default:
    name: stacks
    external: true
```

**If the app should be behind the login page**, add these labels and this network:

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

- Without the last label, the app is closed to everyone. In its place you can name the people in [`app_users`](../../../docs/login.md#decide-who-may-open-an-app) and deploy `tinyauth`. If you do both, the label is ignored.
- Don't publish a port for the app. It would let people skip the login page, and no deploy checks these stacks for it.
- All apps in `tinyauth-apps` can reach each other without the login. If that is a problem for an app, make it a stack in `config/stacks`, which gets a network of its own.
- People who sign in to Tinyauth with GitHub or Google need [another label](https://tinyauth.app/docs/guides/access-controls/).

**For a tile**, add the [`homepage.*` labels](../../../docs/apps.md#give-it-a-homepage-tile) and deploy `homepage`.
