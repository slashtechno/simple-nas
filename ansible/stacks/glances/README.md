# Glances

The host's CPU, memory, temperatures, processes, containers and how full each drive is, live ([Glances](https://nicolargo.github.io/glances/)), at `https://glances.<first private domain>` behind the Tinyauth login.

## Turn it on

[Turn the stack on](../README.md#turn-a-stack-on).

Glances has no login and keeps no data, like Dozzle: it is on a network only Caddy shares and publishes no port. Everyone who may open it (the people `app_users` names for `glances` or under `"*"`, [login.md](../../../docs/login.md#decide-who-may-open-an-app)) sees every process and container; nothing in its page changes the host.

## Data

None. Glances shows the present only; drives that fill up send an alert from the daily disk check ([drive-health.md](../../../docs/drive-health.md)).

## If it breaks

### The network figures are the container's, not the host's

The host's network would need `network_mode: host`, which publishes its port past the login.

### A drive is missing, or the root drive shows as `/mnt`

Glances mounts the folder that holds the drives in `drives`, read-only, so a missing drive does not stop it. The root drive shows under that folder's name (`/mnt`). Each drive must be mounted in a folder below `/` (`/mnt/data`, not `/data`); the deploy checks.

### No SMART data

[Scrutiny](../scrutiny/README.md) reads it.
