# Apps

How to add an app of your own, or change one that comes with this repo. An app runs on a server when its name is in that server's `stacks` list. Apps behind the login also need `caddy` and `tinyauth` in the list.

## How it works

An app is a folder with an ordinary `compose.yml` in it. Your own go in `config/stacks/<name>/`. The ones that come with the repo are in `ansible/stacks/<name>/` ([list](../ansible/stacks/README.md)). The docs and settings call such a folder a stack.

The folder's name is the app's name everywhere: in the `stacks` list, in `just deploy <name>`, and on the server, where the folder is copied to `/opt/stacks/<name>`.

Two things in these Compose files may be new to you:

- **`${DOMAIN}`, `${FAST}` and similar** are filled in on the server, from a `.env` file that the deploy writes. That lets the same Compose file work on every server.
- **Labels** set up the rest. The `caddy` labels give the app its web address, and the `homepage` labels give it a tile on Homepage.

You don't need to know Ansible to add or change an app. Only the extra steps in [The files a stack can hold](#the-files-a-stack-can-hold) use it. [Everyday use](./everyday-use.md#add-an-app-of-your-own) has a complete example of an app behind the login, with a secret and a tile.

## Add a stack

1. Copy the Compose example from the app's own docs into `config/stacks/myapp/compose.yml`. The folder name can have lower-case letters, digits and `-`.
2. Adapt the example. The simplest kind of app is one you open at a port, such as `http://pinas:8080`. For that, change where it stores its data, so that the data is on your data drive and gets backed up:

   ```yaml
   services:
     myapp:
       image: example/myapp:1.2.3
       container_name: myapp
       restart: unless-stopped
       ports:
         - "8080:80"
       volumes:
         - ${FAST}/appdata/myapp:/data    # the example had ./data:/data
   ```

   Anyone on your home network can open that port, so the app should have a login of its own. To give the app an `https://` address, or to put it behind Tinyauth, see [Choose how people sign in](#choose-how-people-sign-in). For passwords, `.env` files and other things an example may contain, see [Change the app's own Compose file](#change-the-apps-own-compose-file).
3. Add `myapp` to `stacks` in `config/host_vars/pinas/vars.yml`. Keep `homepage` last in the list.
4. Check it, then deploy:

   ```bash
   just check-config                    # look for mistakes, without touching the server
   just preview myapp --limit pinas     # show what would change on the server
   just deploy myapp --limit pinas
   ```

If the app is behind the login, deploy Caddy and Tinyauth with it so they learn about it: `just deploy myapp,caddy,tinyauth --limit pinas`. If it has a Homepage tile, add `homepage` too.

`config.example/stacks/example` is a small working app to copy from. It is behind the login and has a data folder and a tile.

## Change a shipped stack

An app's port, version, memory limit, data folder, web address and environment variables are all in its Compose file. You can edit that file directly, or put your changes in a second file that Compose merges over it:

| File | Applies to | When you pull a newer version of this repo |
|---|---|---|
| `ansible/stacks/<name>/compose.yml` | Every server | Git reports a conflict if both of you changed the same lines |
| `config/stacks/<name>/compose.override.yml` | Every server | Your changes stay separate |
| `config/stacks/<name>/compose.<host>.yml` | One server, such as `compose.pinas.yml` | Your changes stay separate |

Editing `compose.yml` is the simplest. The other two hold only the lines you want to change, and also work for your own apps. If you use both, the one for a single server wins. For example:

```yaml
# config/stacks/gitea/compose.pinas.yml
services:
  gitea:
    environment:
      GITEA__log__LEVEL: Debug                  # added, or replaces the one of the same name
    ports: !override ["2222:22", "3300:3000"]   # the whole list
```

Compose [merges](https://docs.docker.com/reference/compose-file/merge/) most things the way you'd expect: a variable or label replaces the one with the same name, and a volume replaces the one with the same path inside the container. Ports are different. Compose keeps the old ones and adds yours, so write `!override` to replace the list.

To see the result of the merge, run `docker compose config` in the app's folder on the server. It prints the secrets too.

To undo a change, delete the lines and deploy again. Some apps save the value and keep using it; [Gitea](../ansible/stacks/gitea/README.md#change-any-gitea-option) is one.

A few options are not in the Compose file because the deploy has to do something with them, such as call the app's API. Those are settings, and `just settings <name>` lists them.

## Change the app's own Compose file

What to do with the things you may find in an app's own example:

| The example has | What to do |
|---|---|
| `image: app:latest` | Write a version, such as `app:1.2.3`, so the app only updates when you choose. |
| `./data:/data`, or a named volume that holds data | Use `${FAST}/appdata/myapp:/data`, or `${PRIMARY}/appdata/myapp:/data` for large files. |
| `ports:` | Keep it if the app has its own login. Remove it if the app goes [behind the login](#choose-how-people-sign-in), because a port would let people skip the login page. |
| A password or token | Write `${MYAPP_PASSWORD}`, and put the real value in the vault as `vault_myapp_password`. |
| Other values under `environment:` | Keep them. |
| A `.env` file, or `env_file: .env` | Move each variable to `environment:`. Its secrets go in the vault, as above. |
| `network_mode: host` | Keep it, and leave out the `networks:` block. |
| Another file, named under `extends:` or `include:` | Put it beside `compose.yml`. Its name can't start with `compose.`. |
| A key that the app only shows you after its first start | See if the app lets you choose the key with an environment variable. If not, deploy once, then put the key in the vault. |

If the app has a database, it also needs a script that [dumps it for the backup](#dump-a-database).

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

Don't write a secret in `compose.yml` itself. That file is in git, and `just preview` prints its changes.

If a value in a Compose file contains a real dollar sign, write `$$`. In the vault, write it as it is.

To see which names an app gets, without the values, run `just facts myapp` and look at `env_names`.

## Choose how people sign in

Tinyauth can handle the sign-in in two ways, and an app can also manage without it:

| | How it works | Good for | Used by |
|---|---|---|---|
| **1. Tinyauth in front** | Caddy shows Tinyauth's login page before anyone reaches the app. | Apps with no login, or one you can switch off | Dozzle, Glances, Dockge |
| **2. A "Sign in with Tinyauth" button** | The app keeps its own user accounts, and you sign in to them with your Tinyauth login. | Apps that support OpenID Connect (OIDC), often listed as "SSO" or "OAuth" in their docs | Gitea, Immich |
| **3. The app's own login** | Tinyauth is not involved. | Everything else | ntfy |

Gitea and Immich use the second way once you set `gitea_sso_enabled` and `immich_sso_enabled` ([login.md](./login.md#let-an-app-sign-in-through-tinyauth)). Their own password login stays available, so you can still get in when Tinyauth is down.

You can also put an app that has its own login behind Tinyauth, if you want the extra protection. People then sign in twice. Crafty is set up like that.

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

The app gets a network that it shares only with Caddy. Such an app believes the user name that Caddy sends, so another container that could reach it directly could go around the login ([more about the networks](./everyday-use.md#choose-ports-names-and-networks)).

People listed under `"*"` in the server's `app_users` setting can open every app. To let someone open only this one, add `myapp: [friend]` there ([login.md](./login.md#decide-who-may-open-an-app)).

The deploy stops if an app behind the login publishes a port, because the port would skip the login page. Some ports are meant to be open, such as SSH or a game server. List those under `x-open-ports`, in the same service:

```yaml
    ports:
      - "2222:22"
    x-open-ports: [2222]   # the port on the server, the left number above
```

Some apps can sign you in from a header that the proxy sends. Tinyauth sends `Remote-User`, `Remote-Name`, `Remote-Email` and `Remote-Groups`. The email is the user's `email` in `vault_users`, or by default `<user>@<private domain>` if there is none. `Remote-Groups` is empty for people who sign in with a password.

### 2. A "Sign in with Tinyauth" button

Give the app the labels and network from [the next section](#3-the-apps-own-login). Then connect the two sides:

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

Every Tinyauth user can sign in this way: `app_users` does not apply here. Who gets an account is up to the app's own settings.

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

You can keep `ports:` as well. The app then also opens at `http://pinas:<port>`.

Put the app's name in the name of every service, such as `myapp_db` and not `db`. The apps on `stacks` find each other by these names, and two services with the same name get mixed up.

## Keep its data backed up

Keep the app's data in `${FAST}/appdata/<app>` or `${PRIMARY}/appdata/<app>` ([which drive?](./drives.md)). Once [backups are on](./backups.md#switch-backups-on), they include it automatically.

The deploy stops if an app keeps data in its own folder (`./data`), because that folder is deleted when you remove the app. If the local backup is on, the deploy also stops for data that the backup would miss, such as a named volume.

Some data isn't worth backing up, because the app can make or download it again. List it under `x-not-backed-up`, using the path inside the container:

```yaml
    volumes:
      - ${FAST}/appdata/myapp:/data
      - cache:/cache
    x-not-backed-up:
      - /data/thumbnails   # made again from the photos
      - /cache             # downloads
```

If a data folder doesn't exist yet, Docker creates it and makes root the owner. An app that runs as another user then can't write to it, and its log says `permission denied`. The app's documentation says which user it runs as, often 1000. Create the folder for that user on the server before the first deploy:

```bash
sudo install -d -o 1000 -g 1000 /mnt/fast/appdata/myapp   # -d: a folder; -o, -g: its owner and group
```

If the folder is already there, change its owner and start the app again:

```bash
sudo chown -R 1000:1000 /mnt/fast/appdata/myapp   # -R: also everything inside
docker restart myapp
```

## Dump a database

Copying a database's files while it runs can give you a backup that doesn't work. So an app with a database needs a script named `dump.sh` in its folder, which saves the data to a file. The script runs before every backup, and the backup takes that file. If backups are on, the deploy stops for an app that runs Postgres, MySQL or MariaDB without a `dump.sh`.

For Postgres, copy this and change the four names at the top:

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

For another database, replace the `pg_dump` line with that database's own dump command. Many small apps keep their data in SQLite, which is a file in the app's data folder. The deploy can't see that, so it doesn't ask for a `dump.sh`. Use the app's own backup command if it has one, as `ansible/stacks/gitea/dump.sh` does. If it has none, stop the app for the moment it takes to copy its folder:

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

This copies the whole folder and keeps three copies, so it suits an app with little data.

For a database that runs in a container of its own, such as Postgres, tell the backup to skip the database's own files, in `compose.yml`:

```yaml
  myapp_db:
    image: postgres:17.6
    container_name: myapp_db
    volumes:
      - ${FAST}/appdata/myapp/postgres:/var/lib/postgresql/data
    x-not-backed-up:
      - /var/lib/postgresql/data   # the path inside the container, as in the volume above
```

Deploy the app and run a backup on the server. Then check that the dump is there and is not almost empty:

```bash
sudo systemctl start backup-local               # dumps the databases, then backs up; returns when it is done
ls -lh /mnt/backup/stack-dumps/myapp-db-*       # with only the cloud backup: /var/lib/backup-work/stack-dumps
```

To get the data back, see [recover.md](./recover.md#an-app-of-your-own).

If you don't mind losing the database, a `dump.sh` with only the line `exit 0` lets the deploy continue. Leave the database's files out as above.

The newest 3 dumps of each app are kept. They are found by the start of the file name, `myapp-`, so don't give another app with a dump a name such as `myapp-two`.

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

Put the file in the app's folder and mount it. Docker doesn't notice when the content of a mounted file changes, so add the label below. The next deploy after a change then recreates the container.

```yaml
    volumes:
      - ./app.toml:/etc/app.toml:ro
    labels:
      files-checksum: ${FILES_CHECKSUM}
```

The label only covers files directly in the app's folder, not in a folder inside it.

Don't put a secret in the file, because a preview shows its contents. If the app only reads a secret from a config file, make the file a template, as `server.yml.j2` and `before.yml` in `ansible/stacks/ntfy/` do.

## Send alerts from it

If the app can send alerts to ntfy, set `myapp_alert_to` in a `vars.yml` to the name of one of your `ntfy_destinations` ([alerts.md](./alerts.md)). You can then use these in its Compose file:

- `${MYAPP_ALERT_URL}`, `${MYAPP_ALERT_USER}` and `${MYAPP_ALERT_PASSWORD}`: the address and the login.
- `${MYAPP_ALERT_SHOUTRRR}`: all three in one `ntfy://` address, which many apps ask for. `ansible/stacks/scrutiny/compose.yml` uses it.

## Run it on several servers

Add the app's name to `stacks` in the `vars.yml` of each server. They all use the same `compose.yml`, and each server has its own copy of the app with its own data. If something must be different on one of them, write that in [`compose.<host>.yml`](#change-a-shipped-stack).

Some apps, such as monitoring tools, have a main part on one server and a small agent on each of the others. Make those two apps, such as `myapp` and `myapp-agent`, and put each in the `stacks` of the servers that need it.

## Build it from source

If the app has no ready-made image, Compose can build it from a git repository:

```yaml
    build: https://github.com/you/app.git#<commit>
```

To update it, change the commit. If you write a branch name instead, such as `#main`, every deploy builds the newest code, and you have no fixed version to go back to.

For a private repository, use a token that can only read the repositories your apps are built from. On GitHub, that is a fine-grained token with read-only access to "Contents". Add it to the vault as `vault_myapp_repo_token`, put this in `before.yml` in the app's folder, and write `build: ./src` in `compose.yml`:

```yaml
- name: Fetch myapp's code
  ansible.builtin.git:
    repo: "https://{{ vault_myapp_repo_token }}@github.com/you/myapp"
    dest: "{{ stack_dest }}/src"
    version: <commit>
  no_log: true   # an error could print the token; to see git's message, run the clone by hand
```

Git saves the token on the server, in `/opt/stacks/myapp/src/.git/config`, where every user of the server can read it. That is why it should only be able to read.

Don't put the token in the address under `build:`, because an error while building could print it.

## The files a stack can hold

Only `compose.yml` is required. For steps that Compose can't do, a folder can also have files with [Ansible tasks](./changing-the-code.md#ansibles-vocabulary), such as `before.yml`. `ansible/roles/stacks/tasks/stack.yml` handles them in this order:

| File | What the deploy does with it |
|---|---|
| `check.yml` | Runs it first, to check settings. `just check-config` runs it too, on the laptop. |
| `before.yml` | Runs its tasks before the app starts, for example to create a folder. `stack_dest` is the app's folder on the server, and `stack_src` the one on the laptop. |
| Other files and folders | Copies them as they are, such as a `Dockerfile` or a config file. It skips `README.md`, `tasks/` and templates (`*.j2`), which `before.yml` can use. |
| `compose.yml` | Copies it as it is. |
| `compose.override.yml`, `compose.<host>.yml` | Copies [your changes](#change-a-shipped-stack) from `config/stacks/<name>/`. |
| `compose.lists.yml.j2` | Fills it in and saves it as `compose.lists.yml`, for an app whose mounts or services follow a list in `vars.yml`. Only `caddy`, `copyparty` and `backups` have one. |
| `.env` | Writes it, from your settings and the vault. Don't make one yourself: the deploy stops if there is one. |
| `dump.sh` | Installs it, to run before every backup. |
| | Starts the app with `docker compose up -d`. |
| `setup.yml` | Runs its tasks after the start, for example to change settings through the app's API. |
| `remove.yml` | Runs when you take the app out of `stacks`, to clean up things outside its folder. Keep the folder on the laptop until that deploy is done. |

A file that you delete or rename on the laptop stays in `/opt/stacks/<name>` on the server. Delete it there too. Compose files are the exception: the deploy removes those itself.

Read an app's folder before you use one that somebody else wrote. Its `before.yml`, `setup.yml` and `remove.yml` run as root on your server, and its `*.j2` files can read your vault.

To keep all your apps in a repository of their own, set `stacks_owner_dir` in `config/group_vars/all/vars.yml` to its folder on the laptop.

## If it breaks

### `${MYAPP_...} has no value`

The Compose file uses a value that you haven't set. Add `myapp_...` to `vars.yml`, or `vault_myapp_...` to the vault if it is secret, or check the spelling.

### `${...} is not one of the names a compose file can use`

This is often a variable from the app's own `.env` example. Replace it with the actual value, or with one of [these names](#what-a-compose-file-can-use).

### `<stack> is behind the login, which needs caddy and tinyauth in stacks and a private_domain`

The app has the label `caddy.import: tinyauth_forwarder`, but this server doesn't run Caddy and Tinyauth, or has no private domain. Set those up, or let the app use [its own login](#3-the-apps-own-login).

### `<stack> is behind the login, but <service> publishes a port that skips it`

Anyone could use that port to open the app without signing in. Remove it from `ports:`, or list it under [`x-open-ports`](#1-tinyauth-in-front) if it is meant to be open. To reach the app without Caddy while you test, use `just tunnel`.

### `<stack> keeps data in /opt/stacks/...`

The app has a volume such as `./data:/data`. That folder is deleted when you remove the app, so write `${FAST}/appdata/<app>` in its place ([Keep its data backed up](#keep-its-data-backed-up)). If the app already has data in the old place, stop it and [copy the data](./drives.md#copy-a-folder-between-drives) to the new folder on the server before you deploy.

### `<stack>: <service> reads .env with env_file`

The `.env` on the server has only the names that the Compose files use as `${...}`, so the app would miss the rest. Remove the `env_file:` line, and write each variable under `environment:` ([how](#change-the-apps-own-compose-file)). The message `.../.env would do nothing` has the same cause: the deploy writes that file itself, so delete yours after you moved its values.

### `A deploy would ignore these files`

A Compose file has a name or place that the deploy doesn't read. Check for one of these:

- The server's name in `compose.<host>.yml` is misspelled. It must be the name in `config/inventory.yml`.
- `config/stacks/<name>/compose.yml` has the same name as an app that comes with the repo. Rename the file to `compose.override.yml` if it holds your changes to that app, or rename the folder if it is an app of your own.
- There is a `compose.override.yml` or `compose.<host>.yml` in `ansible/stacks/`. Move it to `config/stacks/<name>/`.
- The file is named `compose.yaml`. It must be `compose.yml`.
- The folder in `config/stacks/` has no `compose.yml`, and no app that comes with the repo has that name. Check the spelling.

### `<stack> gets ...localhost, because this host has no private names`

The app has to know its own address, but the server has no private domain, so `${DOMAIN}` is only `localhost`. Either [give the server a private domain](./web-access.md#give-the-host-a-private-domain), or write the address that people use in `config/stacks/<stack>/compose.<host>.yml`. The message names the variable to set there. [alerts.md](./alerts.md#run-your-own-ntfy-server) shows such a file for ntfy, and [Gitea's notes](../ansible/stacks/gitea/README.md#settings-worth-knowing) say what Gitea needs.
