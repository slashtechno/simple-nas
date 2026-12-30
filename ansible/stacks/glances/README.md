# Glances

[Glances](https://nicolargo.github.io/glances/) shows live what the server is doing, at `https://glances.<private domain>`. It keeps no data. For a warning when a drive fills up, use the [daily drive check](../../../docs/drive-health.md), and for the health counters of a drive, [Scrutiny](../scrutiny/README.md).

The network figures are those of Glances' own container, not of the server. The root drive shows as `/mnt`, because that folder is on it.

Glances sees only the drives that are mounted below `/mnt`. For a drive mounted somewhere else, such as `/srv/data`, add the folder above it and deploy `glances`:

```yaml
# config/stacks/glances/compose.override.yml
services:
  glances:
    volumes:
      - /srv:/srv:ro,rslave   # ro: read-only; rslave: also show drives that are mounted later
```
