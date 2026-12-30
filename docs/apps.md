# Apps

How to add or change an app. For your first one, follow [the complete example](./everyday-use.md#add-an-app-of-your-own) in the guide, and use this page to look up the rest.

An app is a folder with a `compose.yml` in it, also called a stack. Yours go in `config/stacks/<name>/`, and the ones that come with the repo are in `ansible/stacks/<name>/` ([list](../ansible/stacks/README.md)). A server runs the apps named in its `stacks` setting. The deploy copies each folder to `/opt/stacks/<name>` on the server.

## Add a stack

1. Copy the Compose example from the app's docs into `config/stacks/myapp/compose.yml`. The folder's name can have lower-case letters, digits and `-`.
2. Adapt it. An app that you open at a port can be as short as this:

   ```yaml
   services:
     myapp:
       image: example/myapp:1.2.3
       container_name: myapp
       restart: unless-stopped
       ports:
         - "8080:80"                       # http://pinas:8080, open to everyone on your home network
       volumes:
         - ${FAST}/appdata/myapp:/data     # on the data drive, where the backup finds it
   ```

   | The app's example has | What to do |
   |---|---|
   | `image: app:latest` | Write a version, such as `app:1.2.3`, so the app only updates when you choose. |
   | `./data:/data`, or a named volume that holds data | Use `${FAST}/appdata/myapp:/data`, or `${PRIMARY}/appdata/myapp:/data` for large files. |
   | `ports:` | Keep it if the app has its own login. Remove it if the app goes [behind the login](#choose-how-people-sign-in). |
   | A password or token | Write `${MYAPP_PASSWORD}`, and put the value in the vault as `vault_myapp_password`. |
   | A `.env` file, or `env_file: .env` | Move each variable to `environment:`, and the secrets to the vault. |
   | `network_mode: host` | Keep it, and leave out the `networks:` block. |
   | Another file, named under `extends:` or `include:` | Put it beside `compose.yml`. Its name can't start with `compose.`. |
   | A database | Add a script that [dumps it for the backup](#dump-a-database). |
   | A key that the app only shows you after its first start | See if an environment variable can set it. If not, deploy once, then put the key in the vault. |

3. Add `myapp` to `stacks` in `config/host_vars/pinas/vars.yml`. Keep `homepage` last in the list.
4. Check it, then deploy:

   ```bash
   just check-config                    # look for mistakes, without touching the server
   just preview myapp --limit pinas     # show what would change on the server
   just deploy myapp --limit pinas      # behind the login: myapp,caddy,tinyauth. With a tile: also homepage
   ```

## Change a shipped stack

Port, version, memory limit, data folder, address and environment variables are all in the app's `compose.yml`. You can edit that file, or write only your changes in a second file, which stays separate when you pull a newer version of this repo:

| File | Applies to |
|---|---|
| `config/stacks/<name>/compose.override.yml` | Every server |
| `config/stacks/<name>/compose.<host>.yml` | One server, such as `compose.pinas.yml`. It wins over the other. |

```yaml
# config/stacks/gitea/compose.pinas.yml
services:
  gitea:
    environment:
      GITEA__log__LEVEL: Debug                  # added, or replaces the one of the same name
    ports: !override ["2222:22", "3300:3000"]   # replaces the whole list
```

Variables and labels replace the ones of the same name, and a volume the one with the same path in the container. Ports are added to the old ones unless you write `!override` ([Compose's rules](https://docs.docker.com/reference/compose-file/merge/)). To see the result, run `docker compose config` in the app's folder on the server. It prints secrets too.

To undo a change, delete the lines and deploy again. Some apps save the value and keep using it, such as [Gitea](../ansible/stacks/gitea/README.md#change-any-gitea-option).

A few options are settings instead, because the deploy has to do something with them. `just settings <name>` lists them.

## What a Compose file can use

Values of your own go in `vars.yml`, or in the vault if they are secret. Start the name with the app's name, and write it in capitals in the Compose file:

| You write | The Compose file uses |
|---|---|
| `myapp_port: 8080` in `vars.yml` | `${MYAPP_PORT}` |
| `vault_myapp_password: "..."` in the vault | `${MYAPP_PASSWORD}` |

Only `myapp` can use them. If the app's name has a `-`, write `_` in its place: `my-app` uses `my_app_port`. A value that is the same on every server can stand in the Compose file itself.

The deploy fills in these names for you:

| Name | What it is | Where it comes from |
|---|---|---|
| `${DOMAIN}` | The server's private domain, such as `pinas.example.com` | `private_domain` (`localhost` if the server has none, or doesn't run `caddy`) |
| `${FAST}` | Where the drive for small, busy data is mounted | The entry in `drives` with the role `fast` |
| `${PRIMARY}` | Where the drive for large files is mounted | The entry in `drives` with the role `primary` |
| `${HOST}` | The server's short name, such as `pinas` | `config/inventory.yml` |
| `${ADDRESS}` | The address Ansible uses to reach the server | `ansible_host` in `config/inventory.yml` |
| `${TZ}` | The time zone | `timezone` |
| `${COMPOSE_PROJECT_NAME}` | The app's name, which is its folder's name | Compose itself |
| `${MYAPP_ALERT_URL}`, `${MYAPP_ALERT_USER}`, `${MYAPP_ALERT_PASSWORD}`, `${MYAPP_ALERT_SHOUTRRR}` | Where the app sends its [alerts](#send-alerts-from-it) | `myapp_alert_to` |
| `${FILES_CHECKSUM}` | A value that changes when a file beside `compose.yml` changes, used to recreate the container | Calculated by the deploy ([example](#give-it-a-config-file)) |

To use another setting or a person's password from `vault_users`, point to it. Keep `vault_` in the name of a secret, so that the deploy treats it as one:

```yaml
vault_myapp_files_password: "{{ vault_users.myapp.password }}"   # becomes ${MYAPP_FILES_PASSWORD}
```

Don't write a secret in `compose.yml` itself: that file is in git, and `just preview` prints its changes. For a real dollar sign in a Compose file, write `$$`. In the vault and in `vars.yml`, write it as it is.

`just facts myapp` lists the names an app gets, under `env_names`.

## Choose how people sign in

| | How it works | Good for |
|---|---|---|
| **1. Tinyauth in front** | Caddy shows the server's login page before anyone reaches the app. | Apps with no login, or one you can switch off |
| **2. A "Sign in with Tinyauth" button** | The app has its own accounts, and you sign in to them with your Tinyauth login. | Apps that support OpenID Connect (OIDC), often called "SSO" or "OAuth" |
| **3. The app's own login** | Tinyauth is not involved. | Everything else |

An app with its own login can also go behind Tinyauth for extra protection, as Crafty does. People then sign in twice. For Gitea and Immich, [a setting](./login.md#let-an-app-sign-in-through-tinyauth) adds the button.

### 1. Tinyauth in front

Remove `ports:`, then add these labels and this network:

```yaml
services:
  myapp:
    labels:
      caddy: myapp.${DOMAIN}                 # the app's address
      caddy.import: tinyauth_forwarder       # ask Tinyauth first
      caddy.reverse_proxy: myapp:8080        # the service's name, and the port it listens on inside the container
networks:
  default:
    name: login-${COMPOSE_PROJECT_NAME}      # paste as it is: it becomes login-myapp
    external: true                           # the deploy creates it
```

Then deploy `myapp,caddy,tinyauth`. The app shares this network [only with Caddy](./everyday-use.md#choose-ports-names-and-networks). [`app_users`](./login.md#decide-who-may-open-an-app) says who may open the app.

A published port would skip the login page, so the deploy stops if there is one. If a port is meant to be open, such as SSH or a game server, list it in the same service:

```yaml
    ports:
      - "2222:22"
    x-open-ports: [2222]   # the port on the server, the left number above
```

Some apps can sign you in from a header. Tinyauth sends `Remote-User`, `Remote-Name`, `Remote-Email` and `Remote-Groups`. The email is the user's `email` in `vault_users`, or `<user>@<private domain>` if there is none. `Remote-Groups` is empty for people who sign in with a password.

### 2. A "Sign in with Tinyauth" button

Give the app the labels and network of [an app with its own login](#3-the-apps-own-login). Then connect the two sides:

1. In the app's OpenID Connect settings, use `https://auth.${DOMAIN}` as the provider's address, `myapp` as the client ID and `${MYAPP_OIDC_SECRET}` as the client secret.
2. Put a long random secret in the vault as `vault_myapp_oidc_secret`.
3. Tell Tinyauth about the app, in the server's `vars.yml`:

   ```yaml
   tinyauth_config:
     oidc:
       clients:
         myapp:
           clientId: myapp
           clientSecret: "{{ vault_myapp_oidc_secret }}"
           name: My App
           trustedRedirectUris: ["https://myapp.pinas.example.com/oauth/callback"]   # the app's docs give this address; it must match exactly
   ```

Then deploy `myapp,tinyauth`. Every Tinyauth user can sign in this way, whatever `app_users` says. The app's own settings decide who gets an account.

### 3. The app's own login

```yaml
services:
  myapp:
    labels:
      caddy: myapp.${DOMAIN}
      caddy.import: strip_login_cookie       # don't pass your Tinyauth session on to the app
      caddy.reverse_proxy: myapp:8080
networks:
  default:
    name: stacks         # shared by the apps that have their own login
    external: true
```

You can keep `ports:` as well. If a port is all you need, leave out the `caddy` labels and the `networks:` block.

Put the app's name in the name of every service: `myapp_db`, not `db`. The apps on `stacks` find each other by these names, so with two services called `db`, an app can end up in the other's database.

## Keep its data backed up

Keep the app's data in `${FAST}/appdata/<app>` or `${PRIMARY}/appdata/<app>` ([which drive?](./drives.md)). Once [backups are on](./backups.md#switch-backups-on), they include it automatically.

The deploy stops for data in the app's own folder (`./data`), which is deleted when you remove the app. If the local backup is on, it also stops for data that the backup would miss, such as a named volume.

If the app can make or download some data again, leave it out of the backup. Use the path inside the container:

```yaml
    volumes:
      - ${FAST}/appdata/myapp:/data
      - cache:/cache
    x-not-backed-up:
      - /data/thumbnails   # made again from the photos
      - /cache             # downloads
```

If the app's log says `permission denied`, it runs as a user that doesn't own its data folder, because Docker creates a missing folder as root. The app's docs say which user it runs as, often 1000. Create the folder for that user on the server before the first deploy:

```bash
sudo install -d -o 1000 -g 1000 /mnt/fast/appdata/myapp   # -d: a folder; -o, -g: its owner and group
```

If the folder is already there:

```bash
sudo chown -R 1000:1000 /mnt/fast/appdata/myapp   # -R: also everything inside
docker restart myapp
```

## Dump a database

A copy of a running database's files may not work. So an app with a database needs a `dump.sh` in its folder, which runs before every backup and saves the data to a file. If backups are on, the deploy stops for an app with Postgres, MySQL or MariaDB that has none. **It can't see SQLite**, which many small apps use, so check that yourself.

For Postgres, change the four names at the top:

```bash
#!/bin/bash
# config/stacks/myapp/dump.sh
set -euo pipefail
STACK=myapp           # the app's folder name
CONTAINER=myapp_db    # the database's container_name in compose.yml
DB_USER=myapp         # its POSTGRES_USER
DB_NAME=myapp         # its POSTGRES_DB
DUMP="$1/$STACK-db-$(date +%Y%m%dT%H%M%S).sql.gz"   # $1 is the folder for dumps

# After an unlock the database may still be starting: wait up to 2 minutes.
timeout 120 bash -c "until docker exec $CONTAINER pg_isready --quiet --username=$DB_USER; do sleep 2; done"
# --clean --if-exists: a restore replaces the tables that are there.
docker exec "$CONTAINER" pg_dump --clean --if-exists --username="$DB_USER" "$DB_NAME" | gzip > "$DUMP.tmp"
mv "$DUMP.tmp" "$DUMP"   # only a finished dump gets the name that is kept
```

For a database in a container of its own, leave its files out of the backup, in `compose.yml`:

```yaml
  myapp_db:
    image: postgres:17.6
    container_name: myapp_db
    volumes:
      - ${FAST}/appdata/myapp/postgres:/var/lib/postgresql/data
    x-not-backed-up:
      - /var/lib/postgresql/data   # the path inside the container, as in the volume above
```

For another database server, replace the `pg_isready` and `pg_dump` lines with its own commands.

For SQLite, use the app's own backup command if it has one, as `ansible/stacks/gitea/dump.sh` does. If not, stop the app while you copy its folder:

```bash
#!/bin/bash
# config/stacks/myapp/dump.sh
set -euo pipefail
STACK=myapp       # the app's folder name
CONTAINER=myapp   # its container_name
DATA=/data        # its data folder, inside the container
DUMP="$1/$STACK-data-$(date +%Y%m%dT%H%M%S).tar.gz"

if [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER")" = true ]; then
  trap 'docker start "$CONTAINER" >/dev/null' EXIT   # start it again, also when the copy fails
  docker stop "$CONTAINER" >/dev/null
fi
docker cp "$CONTAINER:$DATA" - | gzip > "$DUMP.tmp"
mv "$DUMP.tmp" "$DUMP"
```

The newest 3 dumps of each app are kept, and this one has the whole folder, so it suits an app with little data.

Deploy the app, run a backup on the server, and check that the dump is not almost empty:

```bash
sudo systemctl start backup-local               # dumps the databases, then backs up; returns when it is done
ls -lh /mnt/backup/stack-dumps/myapp-*          # with only the cloud backup: /var/lib/backup-work/stack-dumps
```

To get the data back, see [recover.md](./recover.md#an-app-of-your-own).

If you don't mind losing the database, write only `exit 0` in `dump.sh`, and leave the files out as above.

Old dumps are found by the start of their name, `myapp-`, and deleted. So don't call another app with a dump `myapp-two`.

## Give it a Homepage tile

Add these labels to the app, then deploy the app and `homepage` ([more about Homepage](../ansible/stacks/homepage/README.md)):

```yaml
    labels:
      homepage.name: My App
      homepage.icon: myapp                # a name from github.com/homarr-labs/dashboard-icons, or mdi-<icon>, si-<icon>
      homepage.href: https://myapp.${DOMAIN}
      homepage.description: What it does
```

## Give it a config file

Put the file in the app's folder and mount it. The label recreates the container when a deploy brings a changed file, which Docker doesn't notice by itself. It covers only files directly in the app's folder.

```yaml
    volumes:
      - ./app.toml:/etc/app.toml:ro
    labels:
      files-checksum: ${FILES_CHECKSUM}
```

Don't put a secret in the file, because a preview shows its contents. If the app only reads a secret from a config file, make the file a template, as `server.yml.j2` and `before.yml` in `ansible/stacks/ntfy/` do.

## Send alerts from it

If the app can send alerts to ntfy, set `myapp_alert_to` in a `vars.yml` to the name of one of your `ntfy_destinations` ([alerts.md](./alerts.md)). You can then use these in its Compose file:

- `${MYAPP_ALERT_URL}`, `${MYAPP_ALERT_USER}` and `${MYAPP_ALERT_PASSWORD}`: the address and the login.
- `${MYAPP_ALERT_SHOUTRRR}`: all three in one `ntfy://` address, which many apps ask for. `ansible/stacks/scrutiny/compose.yml` uses it.

## Run it on several servers

Add the app to `stacks` of each server. Each gets its own copy with its own data. For a value that differs, use a [setting](#what-a-compose-file-can-use) in each server's `vars.yml`, and for other differences [`compose.<host>.yml`](#change-a-shipped-stack).

If an app has a main part on one server and an agent on the others, make those two apps, such as `myapp` and `myapp-agent`.

## Build it from source

If the app has no ready-made image, Compose can build it from a git repository:

```yaml
    build: https://github.com/you/app.git#<commit>
```

To update it, change the commit. With a branch name such as `#main`, every deploy builds the newest code, and you have no fixed version to go back to.

### A private repository

Use a token that can only read the repositories your apps are built from. On GitHub, that is a fine-grained token with read-only access to "Contents". Add it to the vault as `vault_myapp_repo_token`, put this in `before.yml` in the app's folder, and write `build: ./src` in `compose.yml`:

```yaml
- name: Fetch myapp's code
  ansible.builtin.git:
    repo: "https://{{ vault_myapp_repo_token }}@github.com/you/myapp"
    dest: "{{ stack_dest }}/src"
    version: <commit>
  no_log: true   # an error could print the token; to see git's message, run the clone by hand
```

Git saves the token in `/opt/stacks/myapp/src/.git/config`, where every user of the server can read it. Don't put the token in the address under `build:`, because an error while building could print it.

## The files a stack can hold

Only `compose.yml` is required. For steps that Compose can't do, a folder can also have files with [Ansible tasks](./changing-the-code.md#ansibles-vocabulary), such as `before.yml`. `ansible/roles/stacks/tasks/stack.yml` handles them in this order:

| File | What the deploy does with it |
|---|---|
| `check.yml` | Runs it first, to check settings. `just check-config` runs it too, on the laptop. |
| `before.yml` | Runs its tasks before the app starts, for example to create a folder. `stack_dest` is the app's folder on the server, and `stack_src` the one on the laptop. |
| Other files and folders | Copies them as they are, such as a `Dockerfile` or a config file. It skips `README.md`, `tasks/` and templates (`*.j2`), which `before.yml` can use. |
| `compose.lists.yml.j2` | [Adds a line for each item of a list](#repeat-lines-for-a-list) to `compose.yml`. |
| `.env` | Writes it, from your settings and the vault. Don't make one yourself: the deploy stops if there is one. |
| `dump.sh` | Installs it, to run before every backup. |
| | Starts the app with `docker compose up -d`. |
| `setup.yml` | Runs its tasks after the start, for example to change settings through the app's API. |
| `remove.yml` | Runs when you take the app out of `stacks`, to clean up things outside its folder. Keep the folder on the laptop until that deploy is done. |

A file that you delete or rename on the laptop stays in `/opt/stacks/<name>` on the server. Delete it there too. Compose files are the exception: the deploy removes those itself.

Read an app's folder before you use one that somebody else wrote. Its `before.yml`, `setup.yml` and `remove.yml` run as root on your server, and its `*.j2` files can read your vault.

To keep all your apps in a repository of their own, set `stacks_owner_dir` in `config/group_vars/all/vars.yml` to its folder on the laptop.

### Repeat lines for a list

Compose can fill in a value, but it can't repeat a line for each item of a list in `vars.yml`. For that, put a `compose.lists.yml.j2` beside `compose.yml`. With `myapp_folders: [photos, music]` in `vars.yml`, this adds two volumes:

```yaml
services:
  myapp:
    volumes:
{% for name in myapp_folders %}
      - ${FAST}/{{ name }}:/data/{{ name }}
{% endfor %}
```

It adds to `compose.yml` and doesn't replace it. The deploy writes the result to `compose.lists.yml` on the server, and Compose merges the files in this order, where a later one wins: `compose.yml`, `compose.lists.yml`, `compose.override.yml`, `compose.<host>.yml`. Write secrets as `${MYAPP_PASSWORD}` here too, never as `{{ vault_... }}`, because everyone on the server can read this file.

## If it breaks

### `${MYAPP_...} has no value`

Set the value as the message says, or check the spelling.

### `${...} is not one of the names a compose file can use`

This is often a variable from the app's own `.env` example. Replace it with the actual value, or with [a name that starts with the app's name](#what-a-compose-file-can-use).

### `<stack> is behind the login, which needs caddy and tinyauth in stacks and a private_domain`

Add `caddy`, `tinyauth` and a [private domain](./web-access.md#give-the-host-a-private-domain) to this server, or let the app use [its own login](#3-the-apps-own-login).

### `<stack> is behind the login, but <service> publishes a port that skips it`

Remove the port, or list it under [`x-open-ports`](#1-tinyauth-in-front) if it is meant to be open. To reach the app without Caddy while you test, use `just tunnel`.

### `<stack> keeps data in /opt/stacks/...`

Write `${FAST}/appdata/<app>` in place of `./data` ([why](#keep-its-data-backed-up)). If the app already has data in the old place, stop it and [copy the data](./drives.md#copy-a-folder-between-drives) to the new folder on the server before you deploy.

### `<stack>: <service> reads .env with env_file`

The deploy writes `.env` itself, with only the names that the Compose files use as `${...}`. Remove the `env_file:` line and write each variable under `environment:`, with secrets in the vault. For the message `.../.env would do nothing`, do the same and then delete your `.env`.

### `A deploy would ignore these files`

A Compose file has a name or place that the deploy doesn't read. Check for one of these:

- The server's name in `compose.<host>.yml` is misspelled. It must be the name in `config/inventory.yml`.
- `config/stacks/<name>/compose.yml` has the same name as an app that comes with the repo. Rename the file to `compose.override.yml` if it holds your changes to that app, or rename the folder if it is an app of your own.
- There is a `compose.override.yml` or `compose.<host>.yml` in `ansible/stacks/`. Move it to `config/stacks/<name>/`.
- The file is named `compose.yaml`. It must be `compose.yml`.
- The folder in `config/stacks/` has no `compose.yml`, and no app that comes with the repo has that name. Check the spelling.

### `<stack> gets ...localhost, because this host has no private names`

The app has to know its own address, but the server has no private domain, so `${DOMAIN}` is only `localhost`. Either [give the server a private domain](./web-access.md#give-the-host-a-private-domain), or write the address that people use in `config/stacks/<stack>/compose.<host>.yml`. The message names the variable to set there. [alerts.md](./alerts.md#run-your-own-ntfy-server) shows such a file for ntfy, and [Gitea's notes](../ansible/stacks/gitea/README.md#settings-worth-knowing) say what Gitea needs.
