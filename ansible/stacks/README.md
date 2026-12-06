# Shipped stacks

A host runs the stacks named in its `stacks` setting, in that order ([deploy.md](../../docs/deploy.md)). Each stack's settings are a section of [`ansible/roles/stacks/defaults/main.yml`](../roles/stacks/defaults/main.yml); `just settings <name>` prints them. Apps have a README in their folder; the infrastructure stacks are explained on the page of the part they belong to.

| Stack | What it is | Notes |
|---|---|---|
| `backups` | Read-only web viewer of the backups | [backups.md](../../docs/backups.md#add-the-backup-viewer) |
| `caddy` | Reverse proxy: HTTPS names for apps, from container labels | [web-access.md](../../docs/web-access.md#give-the-host-a-private-domain) |
| `cloudflared` | Cloudflare Tunnel: public hostnames without port forwarding | [web-access.md](../../docs/web-access.md#publish-a-public-hostname) |
| `copyparty` | File sharing in the browser, over WebDAV and in apps | [README](copyparty/README.md) |
| `crafty` | Crafty Controller: Minecraft servers | [README](crafty/README.md) |
| `dockge` | Web UI for your own Compose stacks | [README](dockge/README.md) |
| `dozzle` | Every container's logs in a browser, read-only | [README](dozzle/README.md) |
| `garage` | S3-compatible object storage | [README](garage/README.md) |
| `gitea` | Git hosting with an optional Actions runner | [README](gitea/README.md) |
| `homebridge` | HomeKit bridge | [README](homebridge/README.md) |
| `homepage` | Start page with a tile per web app on every host | [README](homepage/README.md) |
| `immich` | Photo and video library | [README](immich/README.md) |
| `ntfy` | Push alerts to your phone | [alerts.md](../../docs/alerts.md#run-your-own-ntfy-server) |
| `scrutiny` | Drive health (SMART) dashboard and alerts | [README](scrutiny/README.md) |
| `tinyauth` | Login page in front of the apps without one | [login.md](../../docs/login.md) |
| `unlock-page` | Unlock and lock the encrypted folders from a browser | [encryption.md](../../docs/encryption.md#add-the-unlock-page) |
