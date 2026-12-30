# Apps: rarer steps

For adding or changing an app, start with [apps.md](./apps.md).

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

Add the app to `stacks` of each server. Each gets its own copy with its own data. For a value that differs, use a [setting](./apps.md#what-a-compose-file-can-use) in each server's `vars.yml`, and for other differences [`compose.<host>.yml`](./apps.md#change-a-shipped-stack).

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
