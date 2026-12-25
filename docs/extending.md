# Extending

For what most apps don't need, such as database dumps, config files or extra steps in Ansible. To add or change an ordinary app, see [apps.md](./apps.md).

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

Add the app's name to `stacks` in the `vars.yml` of each server. They all use the same `compose.yml`, and each server has its own copy of the app with its own data. If something must be different on one of them, write that in [`compose.<host>.yml`](./apps.md#change-a-shipped-stack).

Some apps, such as monitoring tools, have a main part on one server and a small agent on each of the others. Make those two apps, such as `myapp` and `myapp-agent`, and put each in the `stacks` of the servers that need it.

## Build it from source

If the app has no ready-made image, Compose can build it from a git repository:

```yaml
    build: https://github.com/you/app.git#<commit>
```

To update it, change the commit. If you write a branch name instead, such as `#main`, every deploy builds the newest code, and you have no fixed version to go back to.

For a private repository, Compose has no safe way to use a token. Put this in `before.yml` in the app's folder, add `vault_myapp_repo_token` to the vault, and write `build: ./src` in `compose.yml`:

```yaml
- name: Fetch myapp's code
  ansible.builtin.git:
    repo: https://github.com/you/myapp
    dest: "{{ stack_dest }}/src"
    version: <commit>
  environment:   # gives git the token without writing it to a file
    GIT_CONFIG_COUNT: "1"
    GIT_CONFIG_KEY_0: http.https://github.com/.extraHeader
    GIT_CONFIG_VALUE_0: "Authorization: Basic {{ ('x-access-token:' ~ vault_myapp_repo_token) | b64encode }}"
  no_log: true   # an error could print the token; to see git's message, run the clone by hand
```

Don't write `${MYAPP_REPO_TOKEN}` in the Compose file, because the deploy would then write the token to a file on the server.

To keep all your apps in a repository of their own, set `stacks_owner_dir` in `config/group_vars/all/vars.yml` to its folder on the laptop.

Read an app's folder before you use one that somebody else wrote. Its `before.yml`, `setup.yml` and `remove.yml` run as root on your server, and its `*.j2` files can read your vault.

## Add an Ansible role

A role sets up something on the server itself, such as a package or a timer. Copy `ansible/roles/zram/`, which is a small one:

- `defaults/main.yml` has the switch, `<name>_enabled: false`, with a comment that says what it does.
- `tasks/install.yml` sets the part up.
- `tasks/remove.yml` removes the files that `install.yml` wrote.
- `tasks/main.yml` runs the first when the switch is on, and the second when it is off. The second also runs on servers that never had the part, and must change nothing there.

Then add the role to `ansible/site.yml`, with its name as the tag, and its switch to the table in [config.md](./config.md#the-parts).

If the role needs a value calculated from settings, put it in `vars/main.yml` as one `{{ }}` expression. If that takes a loop, write a Python function in `ansible/filter_plugins/derived.py` instead, and use it as a [filter](./how-it-works.md#ansibles-vocabulary).

## The files a stack can hold

Only `compose.yml` is required. For steps that Compose can't do, a folder can also have files with [Ansible tasks](./how-it-works.md#ansibles-vocabulary), such as `before.yml`. `ansible/roles/stacks/tasks/stack.yml` handles them in this order:

| File | What the deploy does with it |
|---|---|
| `check.yml` | Runs it first, to check settings. `just check-config` runs it too, on the laptop. |
| `before.yml` | Runs its tasks before the app starts, for example to create a folder. `stack_dest` is the app's folder on the server, and `stack_src` the one on the laptop. |
| Other files and folders | Copies them as they are, such as a `Dockerfile` or a config file. It skips `README.md`, `tasks/` and templates (`*.j2`), which `before.yml` can use. |
| `compose.yml` | Copies it as it is. |
| `compose.override.yml`, `compose.<host>.yml` | Copies [your changes](./apps.md#change-a-shipped-stack) from `config/stacks/<name>/`. |
| `compose.lists.yml.j2` | Fills it in and saves it as `compose.lists.yml`, for an app whose mounts or services follow a list in `vars.yml`. Only `caddy`, `copyparty` and `backups` have one. |
| `.env` | Writes it, from your settings and the vault. Don't make one yourself: the deploy stops if there is one. |
| `dump.sh` | Installs it, to run before every backup. |
| | Starts the app with `docker compose up -d`. |
| `setup.yml` | Runs its tasks after the start, for example to change settings through the app's API. |
| `remove.yml` | Runs when you take the app out of `stacks`, to clean up things outside its folder. Keep the folder on the laptop until that deploy is done. |

A file that you delete or rename on the laptop stays in `/opt/stacks/<name>` on the server. Delete it there too. Compose files are the exception: the deploy removes those itself.

## Check a change

To check your own `config/`, with your apps:

```bash
just check-config                 # for every server
just check-config --limit pinas   # for one
```

It runs the checks that a deploy makes on the laptop, and connects to no server. What only shows on the server itself needs a [preview](./deploy.md#preview-a-deploy).

If you changed the repo's own code, run `just check`, which GitHub also runs on every push. It checks the code and the docs, and tests them with example settings. The comments in the `justfile` explain each step.

To see the final Compose file of an app, on the server:

```bash
cd /opt/stacks/myapp && docker compose config   # prints secrets too
```
