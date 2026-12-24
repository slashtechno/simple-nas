# Apps

Add an app of your own, or change a shipped one. Switch: the app's name in a host's `stacks`. Needs: `caddy` and `tinyauth` for an app behind the login.

## How it works

An app is a folder with an ordinary `compose.yml`. Its image, ports, data folders, limits and web name are written there, as in any Compose project. The folder's name is the app's name everywhere: in `stacks`, in `just deploy <name>`, and on the host as `/opt/stacks/<name>`. The docs call such a folder a stack.

- **Yours** are in `config/stacks/<name>/`, the **shipped** ones in `ansible/stacks/<name>/` ([list](../ansible/stacks/README.md)).
- **`${NAME}`** in the file is filled in on the host, from a `.env` the deploy writes.
- **Labels** do the wiring: `caddy*` gives the app its web name, `homepage.*` its tile.

You need no Ansible for any of this. What a deploy does with the folder: [how-it-works.md](./how-it-works.md).

## Add a stack

1. Save the app's own Compose example as `config/stacks/myapp/compose.yml`. Name the folder with lower-case letters, digits and `-` only.
2. Adapt it ([what to change](#change-the-apps-own-compose-file)). An app on a host port needs only its data folder moved:

   ```yaml
   services:
     myapp:
       image: example/myapp:1.2.3
       container_name: myapp              # the name `just tunnel` and `docker logs` take
       restart: unless-stopped
       ports:
         - "8080:80"                      # opens at http://pinas:8080, on the home network too
       volumes:
         - ${FAST}/appdata/myapp:/data    # was ./data:/data
   ```

3. Add `myapp` to `stacks` in `config/host_vars/pinas/vars.yml`, anywhere before `homepage`, which stays last.
4. Check and deploy:

   ```bash
   just check-config                    # finds mistakes without reaching the host
   just preview myapp --limit pinas     # the files that would change
   just deploy myapp --limit pinas
   ```

Deploy these with it when they apply: `caddy,tinyauth` for an app behind the login, `homepage` for one with a tile.

`config.example/stacks/example` is a working app behind the login, with a data folder and a tile, to copy from.

## Change the app's own Compose file

| In the app's example | Here |
|---|---|
| `image: app:latest` | a pinned version, `app:1.2.3` |
| `./data:/data`, or a named volume for data | `${FAST}/appdata/myapp:/data`, or `${PRIMARY}/appdata/myapp` for bulk data |
| `ports:` | keep it for an app with its own login, or one you mean to leave open; remove it [behind the login](#choose-how-people-sign-in) |
| a password or token | `${MYAPP_PASSWORD}`, with `vault_myapp_password` in the vault |
| any other value in `environment:` | keep it |
| an `.env` file, `env_file: .env` | write each variable under `environment:`, its secrets as above |
| `network_mode: host` | keep it, with no `networks:` block |
| a file named in `extends:` or `include:` | keep it beside `compose.yml`, under a name that does not start with `compose.` |
| a key the app shows after its first start | its own environment variable for it, if it has one; else the vault, after a first deploy |

An app with a database also needs a [dump](./extending.md#dump-a-database).

## What a Compose file can use

These names, and no others, are filled in. The deploy stops at any other and names it.

| Name | Is | From |
|---|---|---|
| `${DOMAIN}` | the host's private domain, `pinas.example.com` | `private_domain` (`localhost` on a host without `caddy`) |
| `${FAST}` | the mount of the drive for small, busy data | the `drives` entry with the role `fast` |
| `${PRIMARY}` | the mount of the drive for bulk data | the `drives` entry with the role `primary` |
| `${HOST}` | the host's nickname | `config/inventory.yml` |
| `${ADDRESS}` | the address the inventory reaches it at | `ansible_host` |
| `${TZ}` | the time zone | `timezone` |
| `${MYAPP_PASSWORD}` | a secret of the app `myapp` | `vault_myapp_password` in the vault |
| `${MYAPP_ALERT_URL}`, `${MYAPP_ALERT_TOKEN}`, `${MYAPP_ALERT_SHOUTRRR}` | where its [alerts](./extending.md#send-alerts-from-it) go | the setting `myapp_alert_to` |
| `${FILES_CHECKSUM}` | a value that changes with the files beside `compose.yml` | the deploy ([a config file](./extending.md#give-it-a-config-file)) |

- **Secrets:** `vault_<app>_<what>` becomes `${<APP>_<WHAT>}`, in that app alone, with `_` for each `-` in its name. Any character works in the value. Only the secrets its Compose files name reach the host.
- **Never write a secret in `compose.yml`:** it is in git, and a preview prints it.
- **A real dollar sign** is `$$`.

## Choose how people sign in

| The app | Put it | Example |
|---|---|---|
| has no login, or can have it switched off | behind the login | Dozzle, Glances, Dockge |
| can take the user from the proxy (a header such as `Remote-User`) | behind the login | |
| has accounts of its own | on its own login | Gitea, Immich |
| has accounts of its own, but the whole tailnet must not reach it | behind the login; people sign in twice | Crafty |

**Behind the login:** add the labels and the network, and remove `ports:`.

```yaml
services:
  myapp:
    labels:
      caddy: myapp.${DOMAIN}
      caddy.import: tinyauth_forwarder       # Caddy asks Tinyauth first
      caddy.reverse_proxy: myapp:8080        # the service's name, and its port inside the container
networks:
  default:
    name: login-myapp    # login-<app>: shared with Caddy alone
    external: true       # the deploy makes it
```

The people under `"*"` in the host's `app_users` may open every app; to let someone open this one alone, add `myapp: [friend]` ([login.md](./login.md#decide-who-may-open-an-app)).

A published port skips the login, so the deploy stops for one. Allow a port that is meant to be open, such as ssh or a game's, by its left number:

```yaml
    ports:
      - "2222:22"
    x-open-ports: [2222]   # ssh, which has keys of its own
```

Tinyauth sends the app `Remote-User`, `Remote-Name`, `Remote-Email` (the user's `email`, or `<user>@<the parent of the login page's name>`) and `Remote-Groups` (empty for a password login).

**Its own login:** the same block with two values changed, and `ports:` may stay.

- `caddy.import: strip_login_cookie`, which keeps your Tinyauth session from the app ([login.md](./login.md#how-it-works));
- `name: stacks`, the network all such apps share.

**"Sign in with Tinyauth"**, for an app that speaks OpenID Connect: point its OpenID settings at `https://auth.${DOMAIN}`, and name it in the host's `vars.yml`:

```yaml
tinyauth_config:
  oidc:
    clients:
      myapp:
        clientId: myapp
        clientSecret: "{{ vault_myapp_oidc_secret }}"      # and ${MYAPP_OIDC_SECRET} in its compose.yml
        name: My App
        trustedRedirectUris: ["https://myapp.pinas.example.com/oauth/callback"]   # from the app's docs; must match exactly
```

Tinyauth signs in every user to such an app; whom it lets in is the app's own setting.

## Keep its data backed up

Mount data under `${FAST}/appdata/<app>` or `${PRIMARY}/appdata/<app>` ([which drive](./drives.md)), and the backup finds it by itself once [backups are on](./backups.md#switch-backups-on). The deploy stops for data in `/opt/stacks/<app>` (`./data`), which goes with the app. With the local backup on, it also stops for data that backup does not cover, such as a named volume.

Leave out what the app can make again, by its path in the container:

```yaml
    volumes:
      - ${FAST}/appdata/myapp:/data
      - cache:/cache
    x-not-backed-up:
      - /data/thumbnails   # made again from the photos
      - /cache             # downloads
```

Docker creates a missing folder owned by root. For an app that runs as another user, create it on the host first:

```bash
sudo install -d -o 1000 -g 1000 /mnt/fast/appdata/myapp   # -d: a folder; -o, -g: its owner and group
```

## Give it a Homepage tile

Add labels, then deploy `homepage` ([Homepage](../ansible/stacks/homepage/README.md)):

```yaml
      homepage.name: My App
      homepage.icon: myapp                # a name from github.com/homarr-labs/dashboard-icons, or mdi-<icon>, si-<icon>
      homepage.href: https://myapp.${DOMAIN}
      homepage.description: What it does
```

## Change a shipped stack

Port, version, memory limit, data folder, web name, any variable from the app's docs: all are in its Compose file. Change it in one of three places, then deploy the app:

| File | For | When you merge a newer version of this repo |
|---|---|---|
| `ansible/stacks/<name>/compose.yml` | every host; the plain way | git asks you if both changed the same lines |
| `config/stacks/<name>/compose.override.yml` | every host, kept out of this repo | no conflict |
| `config/stacks/<name>/compose.<host>.yml` | one host, by its nickname | no conflict |

The last two hold only what they change, for an app of your own too. Compose lays them over the first, in this order ([its rules](https://docs.docker.com/reference/compose-file/merge/)):

```yaml
# config/stacks/gitea/compose.pinas.yml
services:
  gitea:
    environment:
      GITEA__log__LEVEL: Debug                  # added, or replaces the one of the same name
    ports: !override ["2222:22", "3300:3000"]   # the whole list
```

Compose adds the ports of all the files together, so `!override` is there to replace the list. A label replaces the one of the same name, and a mount the one at the same path in the container: `volumes: ["/mnt/data/plain/ntfy:/var/lib/ntfy"]` moves ntfy's data.

To undo a change, take the lines out and deploy. An app that saves its variables keeps the old value: [Gitea](../ansible/stacks/gitea/README.md#change-any-gitea-option) does.

An option that is not in the Compose file is a setting, for what Compose cannot do alone: `just settings <name>` lists them.

## If it breaks

### `${MYAPP_...} is a secret: add vault_myapp_... to the vault`

The Compose file uses a name no vault entry gives. Add the entry with `just edit vault`, or correct the name.

### `${...} is not one of the names a compose file can use`

Often a variable from the app's own `.env` example. Write a plain value in its place, or use one of [the names](#what-a-compose-file-can-use).

### `<stack> is behind the login, which needs caddy and tinyauth in stacks and a private_domain`

A `caddy.import: tinyauth_forwarder` label on a host without them. Add them, or give the app [its own login](#choose-how-people-sign-in).

### `<stack> is behind the login, but <service> publishes a port that skips it`

Take the line out of `ports:`, or allow the port with `x-open-ports` ([behind the login](#choose-how-people-sign-in)). `just tunnel` opens the page without a port.

### `<stack> keeps data in /opt/stacks/...`

A mount such as `./data:/data`. Use a folder on a data drive: [Keep its data backed up](#keep-its-data-backed-up).
