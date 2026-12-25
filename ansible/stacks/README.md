# The apps that come with the repo

A server runs the apps named in its `stacks` setting. This list says what each one is, which others it needs, and where its notes are. Apps such as Caddy, which the rest of the system builds on, are explained on a page in `docs/`.

| App | What it is | Needs | Notes |
|---|---|---|---|
| `backups` | Browse, download and restore the backups in a browser (Backrest) | the local backup, `caddy`, `tinyauth` | [backups.md](../../docs/backups.md#add-the-backups-page) |
| `caddy` | Web server that gives the apps their `https://` addresses | | [web-access.md](../../docs/web-access.md#give-the-host-a-private-domain) |
| `cloudflared` | Addresses on the internet, through a Cloudflare Tunnel. No open port on your router | | [web-access.md](../../docs/web-access.md#publish-a-public-hostname) |
| `copyparty` | Your files in a browser, over WebDAV and in apps | | [README](copyparty/README.md) |
| `crafty` | Minecraft servers | `caddy`, `tinyauth` | [README](crafty/README.md) |
| `dockge` | Make and run your own Compose stacks in a browser | `caddy`, `tinyauth` | [README](dockge/README.md) |
| `dozzle` | Every container's logs in a browser, read-only | `caddy`, `tinyauth` | [README](dozzle/README.md) |
| `garage` | File storage for apps that use the S3 protocol | `caddy`, `tinyauth` | [README](garage/README.md) |
| `gitea` | Git hosting | | [README](gitea/README.md) |
| `gitea-runner` | Runs Gitea's Actions workflows | `gitea` | [README](gitea-runner/README.md) |
| `glances` | What the server is doing now: processor, memory, temperatures, processes, containers, drive space | `caddy`, `tinyauth` | [README](glances/README.md) |
| `homebridge` | Adds devices to Apple Home that don't support it | | [README](homebridge/README.md) |
| `homepage` | Start page with a tile for each web app on all your servers | `caddy`, `tinyauth` | [README](homepage/README.md) |
| `immich` | Photo and video library | | [README](immich/README.md) |
| `ntfy` | Sends alerts to your phone | | [alerts.md](../../docs/alerts.md#run-your-own-ntfy-server) |
| `scrutiny` | The health counters (SMART) of each drive, with alerts | `caddy`, `tinyauth` | [README](scrutiny/README.md) |
| `tinyauth` | Login page for the apps that have none of their own | `caddy` | [login.md](../../docs/login.md) |
| `unlock-page` | Unlock and lock the encrypted folders from a browser | an entry in `encrypted_folders`, `caddy`, `tinyauth` | [encryption.md](../../docs/encryption.md#add-the-unlock-page) |

## Turn a stack on

1. Add its name to `stacks` in the server's `config/host_vars/pinas/vars.yml`, after the apps it needs. Keep `homepage` last. If it needs `caddy`, the server must also have a [private domain](../../docs/web-access.md#give-the-host-a-private-domain).
2. If its notes name a secret, check that the vault has it. `just setup pinas` adds the missing ones that are random, and lists the ones you have to supply yourself.
3. Deploy it:

   ```bash
   just deploy immich --limit pinas
   ```

   If it needs `tinyauth`, it is behind the login. Deploy Caddy and Tinyauth with it, so that they learn about its address:

   ```bash
   just deploy caddy,tinyauth,dozzle --limit pinas
   ```

   Add `homepage` if you use it, so that the app gets its tile.

## Change, share or remove one

- **Its version, port, address, memory limit and data folders** are in the `compose.yml` in its folder here. [apps.md](../../docs/apps.md#change-a-shipped-stack) shows how to change them.
- **A few apps also have settings in `vars.yml`**, for example for people or shared folders. `just settings <name>` shows them.
- **Who may open it:** see [login.md](../../docs/login.md#decide-who-may-open-an-app).
- **A public address:** see [web-access.md](../../docs/web-access.md#publish-a-public-hostname). Not every app is safe to publish.
- **Get its data back:** see [recover.md](../../docs/recover.md).
- **Remove it:** take it out of `stacks` and run `just deploy stacks --limit pinas`. Its data stays. [Some apps need care](../../docs/deploy.md#switch-a-part-off).
