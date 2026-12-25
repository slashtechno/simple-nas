# Glances

[Glances](https://nicolargo.github.io/glances/) shows live what the server is doing: processor, memory, temperatures, processes, containers, and how full each drive is. It is at `https://glances.<private domain>`, behind the Tinyauth login.

## Turn it on

[Turn the stack on](../README.md#turn-a-stack-on).

Everyone who can open Glances sees every process and container, but can't change anything there. Those are the people whom `app_users` names for `glances` or under `"*"` ([login.md](../../../docs/login.md#decide-who-may-open-an-app)). Glances has no login of its own, so don't publish a port for it.

## Data

None, because Glances only shows the present. For a warning when a drive fills up, use the [daily drive check](../../../docs/drive-health.md).

## If it breaks

### The network figures are the container's, not the host's

Glances sees only its own container's network. Showing the server's would take `network_mode: host`, which would also open its port to your home network, without the login.

### A drive is missing, or the root drive shows as `/mnt`

Glances sees the drives that are mounted below `/mnt`. If yours is mounted somewhere else, such as `/srv/data`, add the folder above it and deploy `glances`:

```yaml
# config/stacks/glances/compose.override.yml
services:
  glances:
    volumes:
      - /srv:/srv:ro,rslave   # ro: read-only; rslave: also show drives that are mounted later
```

The root drive shows as `/mnt`, because that folder is on it.

### No SMART data

Glances can't read a drive's own health counters. [Scrutiny](../scrutiny/README.md) does that.
