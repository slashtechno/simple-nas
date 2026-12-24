# Extending

Add an app as a stack (your own, or shipped in this repo), change a shipped stack, or add a host role. Switch: the stack's name in a host's `stacks`. Needs: `caddy` and `tinyauth` for an app behind the login.

## How it works

A stack is a folder named after the app, holding an ordinary `compose.yml`: its image, ports, data folders, limits and web name are written there, as in any Compose project. The folder name is the stack's name, its tag for `just deploy`, and its folder on the host, `/opt/stacks/<name>`.

A deploy copies the folder to the host, writes a `.env` beside the Compose file and runs `docker compose up -d`. The `.env` is made the same way for every stack: a few values about the host, then that stack's secrets from the vault. Compose fills each `${NAME}` from it. Container labels do the rest: `caddy*` labels give the app its web name, `homepage.*` labels its tile.

Before it changes anything, a deploy or a preview reads every stack's Compose files on the laptop with `docker compose config`. From them it knows the web names, who shares a network with Caddy, and the data the backup must cover.

Your own stacks live in `config/stacks/<name>/`; the shipped ones in `ansible/stacks/<name>/` ([index](../ansible/stacks/README.md)).

## Add a stack

1. Make a folder with the app's own Compose example in it, named `compose.yml`:

   ```bash
   mkdir -p config/stacks/myapp   # myapp: the stack's name, lower-case letters, digits and -
   # save the app's docker-compose.yml as config/stacks/myapp/compose.yml
   ```

2. Change what [the table below](#change-the-apps-own-compose-file) names. For an app on a host port that is the data folder and nothing else:

   ```yaml
   # config/stacks/myapp/compose.yml
   services:
     myapp:
       image: example/myapp:1.2.3
       container_name: myapp              # the name `just tunnel` and `docker logs` take
       restart: unless-stopped
       ports:
         - "8080:80"                      # opens at http://pinas:8080, on the home network too
       volumes:
         - ${FAST}/appdata/myapp:/data    # in place of ./data:/data, so the backup covers it
   ```

   Backups are off until you [switch them on](./backups.md#switch-backups-on).

3. Add `myapp` to the host's `stacks` in `config/host_vars/pinas/vars.yml` (anywhere before `homepage`, which stays last), then check, preview and deploy:

   ```bash
   just check-config                       # on the laptop alone: the deploy's own checks of config/ (below, Check a change)
   just preview myapp --limit pinas        # the files that would change; a preview starts no new container
   just deploy myapp,homepage --limit pinas   # homepage: reads the new tile, if the app has homepage labels
   ```

   With a web name behind the login, deploy `caddy,tinyauth,myapp,homepage`: Caddy joins its network and Tinyauth opens the name. Every deploy also updates what the backup copies and leaves out.

`config.example/stacks/example` is a working stack behind the login, with a data folder and a tile, to copy from. To ship a stack in this repo, put the folder in `ansible/stacks/` with a `README.md` (Turn it on, Data, Settings worth knowing, If it breaks) and a row in [the index](../ansible/stacks/README.md), then run `just check` ([Check a change](#check-a-change)) and `just platforms` (every pinned image has arm64 and x64 builds; needs Docker).

## Change the app's own Compose file

| In the app's example | In the stack |
|---|---|
| `image: app:latest` | a pinned version, `app:1.2.3`; services that must match (a hub and its agent) share one |
| `./data:/data`, or a named volume for data | `${FAST}/appdata/myapp:/data`, or `${PRIMARY}/appdata/myapp` for bulk data ([data](#keep-its-data-backed-up)) |
| `ports: - 8080:8080` | keep it for an app with a login of its own, or one you mean to leave open; remove it behind the login. The deploy stops when two stacks on a host share the left number |
| a plain setting in `environment:` | keep it |
| a password or token | `${MYAPP_PASSWORD}`, with `vault_myapp_password` in the vault ([names](#what-a-compose-file-can-use)) |
| `network_mode: host` (it reads the host's own network) | keep it, with no `networks:` block (`ansible/stacks/homebridge/compose.yml`) |
| no web page (an agent, a worker) | no `caddy` or `homepage` labels |
| an `.env` file beside it | write its plain values in `compose.yml` and put its secrets in the vault; an `env_file: .env` line goes, and each variable the app needs is written under `environment:` |
| a second Compose file it names in `extends:` or `include:` | keep it beside `compose.yml`, under any name that does not start with `compose.` |
| a value you copy from the app after its first start (a key, a token) | the app's own way to set it before the start, when it has one: an environment variable (`ansible/stacks/garage/compose.yml`). Otherwise the vault, after a first deploy. |

## What a Compose file can use

These names, and no others, are filled in:

| Name | Is | From |
|---|---|---|
| `${DOMAIN}` | the host's private domain, `pinas.example.com` | `private_domain`, on a host with `caddy` in `stacks` (`localhost` on any other) |
| `${FAST}` | the mount of the drive for small, busy data | the `drives` entry with the role `fast` |
| `${PRIMARY}` | the mount of the drive for bulk data | the `drives` entry with the role `primary` |
| `${HOST}` | the host's nickname | `config/inventory.yml` |
| `${ADDRESS}` | the address the inventory reaches it at | `ansible_host` |
| `${TZ}` | the time zone | `timezone` |
| `${MYAPP_PASSWORD}` | a secret of the stack `myapp` | `vault_myapp_password` in the vault |
| `${MYAPP_ALERT_URL}`, `${MYAPP_ALERT_TOKEN}`, `${MYAPP_ALERT_SHOUTRRR}` | where its alerts go ([alerts](#send-alerts-from-it)) | the setting `myapp_alert_to` |
| `${FILES_CHECKSUM}` | a value that changes with the files beside `compose.yml` ([a config file](#give-it-a-config-file)) | the deploy |

- **A secret:** the vault entry `vault_<stack>_<what>` is `${<STACK>_<WHAT>}` in that stack, and in no other, with `_` for a `-` in the stack's name. Only an entry its Compose files name reaches the host. Any character works in it. A user name and its password go in together (`vault_myapp_user`, `vault_myapp_password`). Never write a secret in `compose.yml`: it is in git and a preview prints it. A shipped stack's secret is also listed in `config.example`'s vault, with a value such as `change-me-generate-with-openssl-rand-base64-24`, which `just setup` replaces with a random one.
- **A real dollar sign** in a Compose file is `$$`.
- The deploy stops, and names the variable, for one that nothing sets.

## Choose how people sign in

What the app does about logins decides its network, its labels and who may open it. Take the first row that fits:

| The app | Do | Example |
|---|---|---|
| Has no login, or can trust the proxy's user (a header such as `Remote-User` or `Remote-Email`), or can sign everyone in as one account | Behind the login: on its own network with Caddy, no port. Switch the app's own login off, or point it at the header. | Dozzle, Glances (no login), Dockge (one account) |
| Has accounts of its own | Its own login, with a web name, a host port or both. Add "Sign in with Tinyauth" if it speaks OpenID Connect. | Gitea, Immich |
| Has accounts of its own you cannot switch off, and must not be open to everyone on the tailnet | Behind the login; people sign in twice, at Tinyauth and then in the app. | Crafty |

**Behind the login**, add the labels and the network, and remove `ports:`:

```yaml
services:
  myapp:
    labels:
      caddy: myapp.${DOMAIN}
      caddy.import: tinyauth_forwarder       # Caddy asks Tinyauth first
      caddy.reverse_proxy: myapp:8080        # the service's name and the port it listens on inside its container
networks:
  default:
    name: login-myapp    # login-<stack>: shared with Caddy alone
    external: true       # the deploy makes it
```

- Tinyauth decides who may open it, from `app_users` ([login.md](./login.md#decide-who-may-open-an-app)): deploy `tinyauth` too.
- Never publish the web page's port. A port skips the login, and an app that trusts a header would believe anyone who sends one. The deploy stops for any port of the stack that the network can reach.
- A port that is meant to be open, such as a game's or ssh, which the login cannot cover, is allowed by its left number, under the same service:

  ```yaml
      ports:
        - "2222:22"
      x-open-ports: [2222]   # ssh, which has keys of its own
  ```
- Tinyauth sends four headers: `Remote-User`, `Remote-Name`, `Remote-Email` (the user's `email`, or `<user>@<the parent of the login page's name>`) and `Remote-Groups` (a provider login's groups; empty for a password login).

**Its own login:** the same block with `caddy.import: strip_login_cookie`, so the app never gets the Tinyauth session your browser sends to every name ([login.md](./login.md#how-it-works)), and `name: stacks`, the network every such app shares.

To add "Sign in with Tinyauth", name the app as a client in `tinyauth_config`, with a secret of your own from the vault, and point the app's OpenID settings at `https://auth.${DOMAIN}`:

```yaml
# the host's vars.yml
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

- Small, busy data goes under `${FAST}/appdata/<stack>`, bulk data under `${PRIMARY}/appdata/<stack>` ([drives.md](./drives.md)). Every deploy reads the folders the containers can write to and stops for one the local backup does not cover ([backups.md](./backups.md#choose-what-is-backed-up)), such as a named volume, and for one inside `/opt/stacks/<name>` (`./data`), which goes with the stack.
- What the app makes again is named beside the mount, by its path in the container, with the reason. The backup leaves it out, and it may be a named volume:

  ```yaml
      volumes:
        - ${FAST}/appdata/myapp:/data
        - cache:/cache
      x-not-backed-up:
        - /data/thumbnails   # made again from the photos
        - /cache             # downloads
  ```

- Docker creates a missing folder owned by root. For an app that runs as another user, create it in `before.yml` with its owner, or on the host (`sudo install -d -o 1000 -g 1000 /mnt/fast/appdata/myapp`).
- A database is backed up by a [dump](#dump-a-database), not its files.

## Dump a database

A `dump.sh` in the stack's folder runs before every backup. It writes one file, `<stack>-<what>-<date>...`, into the folder it gets as `$1`. The newest 3 files whose names start with `<stack>-` are kept, so no other stack with a dump may be named `<stack>-<word>`. With a backup on, the deploy stops for a stack that runs a Postgres, MySQL or MariaDB image and has none.

For Postgres, change the four names at the top:

```bash
#!/bin/bash
# config/stacks/myapp/dump.sh
set -euo pipefail
STACK=myapp           # the stack's name
CONTAINER=myapp_db    # the database's container_name in compose.yml
DB_USER=myapp         # its POSTGRES_USER
DB_NAME=myapp         # its POSTGRES_DB
DUMP="$1/$STACK-db-$(date +%Y%m%dT%H%M%S).sql.gz"

# After an unlock the database may still be starting: wait up to 2 minutes.
timeout 120 bash -c "until docker exec $CONTAINER pg_isready --quiet --username=$DB_USER; do sleep 2; done"
# --clean --if-exists: a restore replaces the tables that are there.
docker exec "$CONTAINER" pg_dump --clean --if-exists --username="$DB_USER" "$DB_NAME" | gzip > "$DUMP.tmp"
mv "$DUMP.tmp" "$DUMP"   # only a finished dump gets the name that is kept
```

Beside it, leave the live files out of the backup, in `compose.yml`:

```yaml
  myapp_db:
    image: postgres:17.6
    container_name: myapp_db
    volumes:
      - ${FAST}/appdata/myapp/postgres:/var/lib/postgresql/data
    x-not-backed-up:
      - /var/lib/postgresql/data   # the live database, the same path as in the mount: dump.sh copies it
```

After the deploy, run a backup and look for the file ([backups.md](./backups.md)). Restoring it: [recover.md](./recover.md#an-app-of-your-own). For another kind of database, put its own dump command in the place of `pg_dump`; for SQLite, the app's own backup command where it has one (`ansible/stacks/gitea/dump.sh`).

## Give it a config file

Put the file in the stack's folder and mount it. Compose does not see that a mounted file changed, so give the service a label that does; the next deploy then recreates its container:

```yaml
    volumes:
      - ./app.toml:/etc/app.toml:ro
    labels:
      files-checksum: ${FILES_CHECKSUM}   # changes when any file directly in the folder does, Compose files aside
```

The file is readable on the host and its changes show in a preview, so it holds no secret. For a secret in a config file, see `server.yml.j2` and `before.yml` in `ansible/stacks/ntfy/`.

## Give it a Homepage tile

A tile comes from the container's `homepage.*` labels and shows after the next deploy of `homepage` ([Homepage](../ansible/stacks/homepage/README.md)).

```yaml
      homepage.name: My App
      homepage.icon: myapp                # a name from github.com/homarr-labs/dashboard-icons, or mdi-<icon>, si-<icon>
      homepage.href: https://myapp.${DOMAIN}
      homepage.description: What it does
```

## Send alerts from it

Set `myapp_alert_to` in a `vars.yml` to the name of an `ntfy_destinations` entry ([alerts.md](./alerts.md)). The stack's `.env` then has the address and token as `${MYAPP_ALERT_URL}` and `${MYAPP_ALERT_TOKEN}`, and both in one `ntfy://...` address, the form many apps ask for, as `${MYAPP_ALERT_SHOUTRRR}` (`ansible/stacks/scrutiny/compose.yml`).

## Run it on several hosts

List the stack in each host's `stacks`. An app with a hub and agents on other hosts is two stacks, `myapp` and `myapp-agent`. What differs on one host goes in `compose.<host>.yml` ([below](#change-a-shipped-stack)).

## Change a shipped stack

Everything about an app that is not a list of people or folders is in its Compose file: port, version, memory limit, data folder, web name, and any variable from the app's own docs. There are three places to change it:

| Change it in | For | Merging a newer version of this repo |
|---|---|---|
| `ansible/stacks/<name>/compose.yml` | every host that runs it, in your copy of this repo: the plain way, one file to read | git asks you when upstream changed the same lines |
| `config/stacks/<name>/compose.override.yml` | every host that runs it, kept out of this repo | never conflicts |
| `config/stacks/<name>/compose.<host>.yml` | one host alone, `<host>` its nickname in the inventory | never conflicts |

```yaml
# ansible/stacks/dozzle/compose.yml, under environment:, or the same lines in one of the other two files:
services:
  dozzle:                    # the service's name in the Compose file
    environment:
      DOZZLE_LEVEL: debug    # a variable from the app's own docs
```

The other two files hold only what they add or change; Compose lays them over the first in the table's order ([its rules](https://docs.docker.com/reference/compose-file/merge/)). A variable, a label and a mount (by its path in the container) replace the one of the same name. Ports add up, so moving one needs `!override`, which replaces the whole list:

```yaml
# config/stacks/gitea/compose.pinas.yml: Gitea's web page on port 3300, on pinas alone
services:
  gitea:
    ports: !override ["2222:22", "3300:3000"]   # "host:container"
```

A data folder moves the same way: `volumes: ["/mnt/data/plain/ntfy:/var/lib/ntfy"]`.

A deploy stops for a Compose file it would not read: a name that is no host of the inventory, `.yaml` for `.yml`, a folder that is no stack, or a whole `compose.yml` in `config/stacks/` for a shipped stack.

Deploy the stack to apply it, on every host that runs it. A port, a name or a folder the deploy itself uses (the login page's name, Immich's API port) is read from the merged files, so it is written once. To undo a change, take the lines out and deploy. An app that saves its variables keeps the old value: [Gitea](../ansible/stacks/gitea/README.md#change-any-gitea-option) does.

## Keep stacks elsewhere

- **Code in a git repository:** `build: https://github.com/you/app.git#<commit>` in `compose.yml`, so a deploy changes nothing until you change the commit. A branch name in place of the commit (`#main`) builds the branch's latest commit at every deploy: no edit to update, but no pin to go back to, and a deploy needs the repository reachable.
- **Code in a private repository:** Compose cannot pass a token, so the stack's `before.yml` clones it with the token from the vault, and `compose.yml` builds `./src`. The token goes in git's environment as a header, so it is written to no file and no command line (never write `${MYAPP_REPO_TOKEN}` in a Compose file, which would put it in the stack's `.env`):

  ```yaml
  - name: Fetch myapp's code
    ansible.builtin.git:
      repo: https://github.com/you/myapp
      dest: "{{ stack_dest }}/src"
      version: <commit>                      # change it to update, or a branch (main) to follow its latest commit
    environment:
      GIT_CONFIG_COUNT: "1"
      GIT_CONFIG_KEY_0: http.https://github.com/.extraHeader
      GIT_CONFIG_VALUE_0: "Authorization: Basic {{ ('x-access-token:' ~ vault_myapp_repo_token) | b64encode }}"
    no_log: true   # a failure would print the token; run the clone by hand to see git's error
  ```
- **Your stacks in a repository of their own:** set `stacks_owner_dir` in `config/group_vars/all/vars.yml` to its checkout.

Read a stack someone else wrote before you list it: its `before.yml`, `setup.yml` and `remove.yml` run as root on the host, and its `*.j2` files render on your laptop with the vault open.

## Add an Ansible role

For something on the host itself (a package, a system setting, a timer), copy the shape of `ansible/roles/zram/`: a `<name>_enabled: false` default with a comment, and a `tasks/main.yml` that imports `install.yml` when it is on and `remove.yml`, which removes what `install.yml` wrote, when it is off. Import it in `ansible/site.yml` with a tag of its name.

A value worked out from settings is one `{{ }}` expression in the role's `vars/main.yml`. When it takes a loop to build, write it as a Python function in `ansible/filter_plugins/worked_out.py` and call it there as a filter, as `drive_mounts` does in `ansible/roles/storage/vars/main.yml`.

## The files a stack can hold

Only `compose.yml` is required, and most stacks need nothing else. The files that end in `.yml` below hold Ansible tasks, for what Compose cannot do. A deploy handles them in this order (`ansible/roles/stacks/tasks/stack.yml`):

| File | What the deploy does with it |
|---|---|
| `check.yml` | Runs first: asserts on the settings and nothing else, since `just check-config` runs it on the laptop. |
| `before.yml` | Runs its tasks next: data folders with an owner, a file the app reads at its start. `stack_dest` is the folder on the host, `stack_src` the one on the laptop. |
| `tasks/` | Not run by itself and not copied: more task files, which `before.yml`, `setup.yml` or `remove.yml` import (`ansible/stacks/cloudflared/`). |
| other files and folders | Copied as they are (a `Dockerfile`, a config file). A `*.j2` is not copied: `before.yml` renders it. |
| `compose.yml` | Copied as it is. |
| `compose.lists.yml.j2` | Renders it to `compose.lists.yml`, merged over `compose.yml`, for mounts or services that follow a list in `vars.yml`. Only `caddy`, `copyparty` and `backups` have one. |
| `compose.override.yml`, `compose.<host>.yml` | From `config/stacks/<name>/`, copied and merged last. |
| (`.env`) | Written, mode 0600: the shared values and the secrets the Compose files name. A preview says only that it changed. A `.env` of your own in the folder stops the deploy. |
| `dump.sh` | Installed as the dump run before every backup. |
| (start) | `docker compose up -d`, building when the file has `build:`. |
| `setup.yml` | Runs its tasks after the start, for an app configured through its API (`ansible/stacks/immich/setup.yml`). |
| `remove.yml` | Runs when the stack leaves `stacks`, before it stops, to clean up what it keeps outside its folder. Keep the stack's folder until that deploy. |

A deploy copies and never prunes: a file you delete or rename in the stack's folder, Compose files aside, stays in `/opt/stacks/<name>`. Delete it there, or take the stack out of `stacks` and put it back.

## Check a change

`just check` runs `_lint`, `_syntax`, `_vars`, `_links` and `_test`; the `justfile` comment above each says what it checks, and `just _lint` runs one alone. `_test` renders every shipped stack and the template, and has Compose read each from the folder a deploy would write.

`just check` tests the repo. To check your own `config/`, stacks and `compose.override.yml` files included:

```bash
just check-config                 # every host; it reaches none of them and writes nothing
just check-config --limit pinas   # one host
```

It runs the checks a deploy makes on the laptop, with the same messages, and has Compose read each stack. It opens the vault as a deploy does, and prints no secret. Only a preview sees the host itself. A misspelt name in `vars.yml` is found by `just check`.

To see what Compose makes of a stack, on the host:

```bash
cd /opt/stacks/myapp && docker compose config   # the merged result, with the secrets filled in
```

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
