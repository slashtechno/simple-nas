# Dockge

A web page to make and run Compose stacks of your own ([Dockge](https://github.com/louislam/dockge)), at `https://dockge.<first private domain>` behind the Tinyauth login.

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on), open Dockge and create the first account.
2. Deploy `dockge` again. That switches Dockge's own login off, so Tinyauth is its only login.

Dockge has the Docker socket, so whoever opens it controls every container on the host. That is the people `app_users` names for `dockge` or under `"*"`, so keep both short ([login.md](../../../docs/login.md#decide-who-may-open-an-app)). Only Caddy shares its network and it publishes no port: do not publish one in a `compose.override.yml`.

## Data

- `dockge_stacks_dir` (fast drive): the stacks you make, one folder each with a `compose.yaml` and its data. The backup covers it. They are yours, not Ansible's: a deploy never touches them, taking `dockge` out of `stacks` leaves them running, and deleting a stack is deleting its folder.
- `dockge_data_dir` (fast drive): Dockge's users and settings. The backup covers it.

## Settings worth knowing

### Give a stack made in Dockge a name or a tile

- A private name for an app with its own login: join the `stacks` network and add `caddy` labels ([web-access.md](../../../docs/web-access.md)), with `caddy.import: strip_login_cookie` so the app never gets your Tinyauth session. Anyone who can make a stack can give it one.
- A private name behind the login: join the `tinyauth-apps` network instead, name it under the first private domain, and add two labels to the `caddy` ones. Tinyauth reads the second from the container, through a socket proxy that can read every container, secrets in their settings included, and change none, so no deploy is needed. The stacks made in Dockge share that network, so they can reach each other; one that must not, make a stack of your own in `config/stacks` ([extending.md](../../../docs/extending.md)), which gets a network of its own. Keep `dockge` in `stacks` while any stack made in it has a name behind the login: without it, Caddy leaves `tinyauth-apps` and Tinyauth stops reading their labels, so those names close at the next deploy:

  ```yaml
  labels:
    caddy: myapp.pinas.example.com
    caddy.reverse_proxy: myapp:8080
    caddy.import: tinyauth_forwarder               # Caddy asks Tinyauth first
    tinyauth.apps.myapp.users.allow: alice,bob     # who may open it; myapp is the first part of the name
  ```

  A name with no such label is closed to everyone. A name the deploy already has a rule for (a stack's name, or one in `app_users`) keeps that rule, and the label is ignored. More labels, such as `oauth.whitelist` for a provider login: [Tinyauth's access controls](https://tinyauth.app/docs/guides/access-controls/).
- A [Homepage](../homepage/README.md) tile: add `homepage.*` labels.

## If it breaks

### Dockge still shows its own login

It has no account yet, or the second deploy has not run. Create the account, then deploy `dockge` again.
