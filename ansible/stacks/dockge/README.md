# Dockge

A web page to make and run Compose stacks of your own ([Dockge](https://github.com/louislam/dockge)), at `https://dockge.<first private domain>` behind the Tinyauth login.

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on), open Dockge and create the first account.
2. Deploy `dockge` again. That switches Dockge's own login off, so Tinyauth is its only login.

Dockge has the Docker socket, so whoever opens it controls every container on the host: name its users in `app_users` ([login.md](../../../docs/login.md#decide-who-may-open-an-app)). Only Caddy shares its network and it publishes no port: do not publish one in a `compose.override.yml`.

## Give a stack made in Dockge a name or a tile

- A web name: join the `services` network and add `caddy` labels ([web-access.md](../../../docs/web-access.md)). Anyone who can make a stack can give it one.
- A web name behind the login: put it in `caddy_sites` with `import: tinyauth_forwarder`, not in labels. The login refuses every name it has no rule for, and it makes rules only from `stacks` and `caddy_sites`, which a deploy reads; a Dockge stack is in neither.
- A [Homepage](../homepage/README.md) tile: add `homepage.*` labels.

## Data

- `dockge_stacks_dir` (fast drive): the stacks you make, one folder each with a `compose.yaml` and its data. The backup covers it. They are yours, not Ansible's: a deploy never touches them, taking `dockge` out of `stacks` leaves them running, and deleting a stack is deleting its folder.
- `dockge_data_dir` (fast drive): Dockge's users and settings. The backup covers it.

## If it breaks

### Dockge still shows its own login

It has no account yet, or the second deploy has not run. Create the account, then deploy `dockge` again.
