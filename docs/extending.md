# Extending

What most apps do not need: database dumps, config files, alerts, steps Compose cannot do, and parts of the host itself. Adding or changing an ordinary app is in [apps.md](./apps.md).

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

## Send alerts from it

Set `myapp_alert_to` in a `vars.yml` to the name of an `ntfy_destinations` entry ([alerts.md](./alerts.md)). The stack's `.env` then has the address and token as `${MYAPP_ALERT_URL}` and `${MYAPP_ALERT_TOKEN}`, and both in one `ntfy://...` address, the form many apps ask for, as `${MYAPP_ALERT_SHOUTRRR}` (`ansible/stacks/scrutiny/compose.yml`).

## Run it on several hosts

List the stack in each host's `stacks`. An app with a hub and agents on other hosts is two stacks, `myapp` and `myapp-agent`. What differs on one host goes in `compose.<host>.yml` ([below](./apps.md#change-a-shipped-stack)).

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

A value worked out from settings is one `{{ }}` expression in the role's `vars/main.yml`. When it takes a loop to build, write it as a Python function in `ansible/filter_plugins/derived.py` and call it there as a filter, as `drive_mounts` does in `ansible/roles/storage/vars/main.yml`.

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

It runs the checks a deploy makes on the laptop, with the same messages, and has Compose read each stack. It opens the vault as a deploy does, and prints no secret. Only a preview sees the host itself. It also names a misspelt setting in `vars.yml`, as a warning; `just check` fails on one.

To see what Compose makes of a stack, on the host:

```bash
cd /opt/stacks/myapp && docker compose config   # the merged result, with the secrets filled in
```
