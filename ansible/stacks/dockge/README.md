# Dockge

A web page to make and run Compose stacks of your own ([Dockge](https://github.com/louislam/dockge)), at `https://dockge.<first private domain>` behind the Tinyauth login.

## Turn it on

1. Add `dockge` to the host's `stacks`, after `caddy` and `tinyauth`. The host needs a `caddy_private_domains` entry.
2. Deploy, open Dockge and create the first account.
3. Deploy again. That switches Dockge's own login off, so Tinyauth is its only login.

```bash
just deploy dockge --limit pinas   # this one stack, on the host pinas; run it for steps 2 and 3
```

## Data

- `dockge_stacks_dir` (fast drive): the stacks you make, one folder each with a `compose.yaml` and its data. The backup covers it. They are yours, not Ansible's: a deploy never touches them, taking `dockge` out of `stacks` leaves them running, and deleting a stack is deleting its folder.
- `dockge_data_dir` (fast drive): Dockge's users and settings. The backup covers it.

Restore: [recover.md](../../../docs/recover.md).

## Settings worth knowing

Dockge has no settings beyond the two folders (`just settings dockge`). For a stack you make in it:

- A web name: join the `services` network and add `caddy` labels ([web-access.md](../../../docs/web-access.md)).
- A [Homepage](../homepage/README.md) tile: add `homepage.*` labels.

Dockge has the Docker socket, so it controls every container on the host. Only Caddy shares its network and it publishes no port: do not publish one in a `compose.override.yml`. Anyone who can make a stack can also give it a web name.

## If it breaks

### Dockge still shows its own login

It has no account yet, or the second deploy has not run. Create the account, then deploy `dockge` again.

### Tinyauth is down and Dockge cannot be opened

Dockge has no other way in from a browser. Use ssh and `docker compose` in the stack's folder under `dockge_stacks_dir`.
