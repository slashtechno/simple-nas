# Shipped stacks

A host runs the stacks named in its `stacks` setting, in that order ([deploy.md](../../docs/deploy.md)). Apps have a README in their folder; the infrastructure stacks are explained on the page of the part they belong to.

| Stack | What it is | Needs | Notes |
|---|---|---|---|
| `backups` | Browse, download and restore the backups in a browser (Backrest) | the local backup, `caddy`, `tinyauth` | [backups.md](../../docs/backups.md#add-the-backups-page) |
| `caddy` | Reverse proxy: HTTPS names for apps, from container labels | | [web-access.md](../../docs/web-access.md#give-the-host-a-private-domain) |
| `cloudflared` | Cloudflare Tunnel: public hostnames without port forwarding | | [web-access.md](../../docs/web-access.md#publish-a-public-hostname) |
| `copyparty` | File sharing in the browser, over WebDAV and in apps | | [README](copyparty/README.md) |
| `crafty` | Crafty Controller: Minecraft servers | `caddy`, `tinyauth` | [README](crafty/README.md) |
| `dockge` | Web UI for your own Compose stacks | `caddy`, `tinyauth` | [README](dockge/README.md) |
| `dozzle` | Every container's logs in a browser, read-only | `caddy`, `tinyauth` | [README](dozzle/README.md) |
| `garage` | S3-compatible object storage | `caddy`, `tinyauth` | [README](garage/README.md) |
| `gitea` | Git hosting | | [README](gitea/README.md) |
| `gitea-runner` | Runs Gitea's Actions workflows | `gitea` | [README](gitea-runner/README.md) |
| `glances` | Live host view: CPU, memory, temperatures, processes, containers, how full each drive is | `caddy`, `tinyauth` | [README](glances/README.md) |
| `homebridge` | HomeKit bridge | | [README](homebridge/README.md) |
| `homepage` | Start page with a tile per web app on every host | `caddy`, `tinyauth` | [README](homepage/README.md) |
| `immich` | Photo and video library | | [README](immich/README.md) |
| `ntfy` | Push alerts to your phone | | [alerts.md](../../docs/alerts.md#run-your-own-ntfy-server) |
| `scrutiny` | Drive health (SMART) dashboard and alerts | `caddy`, `tinyauth` | [README](scrutiny/README.md) |
| `tinyauth` | Login page in front of the apps without one | `caddy` | [login.md](../../docs/login.md) |
| `unlock-page` | Unlock and lock the encrypted folders from a browser | `caddy`, `tinyauth` | [encryption.md](../../docs/encryption.md#add-the-unlock-page) |

## Turn a stack on

Add its name to the host's `stacks`, after the stacks in its Needs column. A stack that needs `caddy` also needs `private_domain` on the host. Add the vault names its README or page lists (`just setup pinas` fills the random ones), then deploy:

```bash
just deploy immich --limit pinas            # this one stack, on the host pinas
just deploy caddy,tinyauth,dozzle --limit pinas   # behind the login: Caddy joins its network, Tinyauth opens its name
```

- Its port, version, limits, data folders, name and the app's own options: `compose.yml` in its folder here ([extending.md](../../docs/extending.md#change-a-shipped-stack)).
- The settings a few stacks have besides (people, folders, single sign-on): `just settings <name>`.
- A public name: a `cloudflared_ingress` entry pointed at the tunnel service its README names ([web-access.md](../../docs/web-access.md#publish-a-public-hostname)).
- Restore its data: [recover.md](../../docs/recover.md).
- Who may open it: [login.md](../../docs/login.md#decide-who-may-open-an-app).
- Turn it off: [deploy.md](../../docs/deploy.md#switch-a-part-off).
