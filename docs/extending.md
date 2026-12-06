# Extending

Add an app of your own as a stack, change a shipped stack, or add a host role. Switch: the stack's name in a host's `stacks`. Settings: a stack's `.env.j2`. Needs: nothing for a bare stack; `caddy` and `tinyauth` for a web name behind the login.

## How it works

A stack is a folder named after the app: yours in `config/stacks/<name>/`, synced with the rest of `config/` ([config.md](./config.md)); the shipped ones in `ansible/stacks/<name>/` ([index](../ansible/stacks/README.md)). The folder name is the stack's name and its tag for `just deploy`. On the host it becomes `/opt/services/<name>`. Only `compose.yml` (or `compose.yml.j2`) is required. A deploy handles the files in this order (`ansible/roles/stacks/tasks/stack.yml`):

| File | What a deploy does with it |
|---|---|
| `before.yml` | Runs its Ansible tasks first: checks, data folders, an app config file rendered from another `*.j2`. `stack_src` is the folder on the laptop, `stack_dest` the one on the host. |
| `compose.yml`, any other file or folder | Copies them as they are. |
| `compose.override.yml` | For a shipped stack: [Change a shipped stack](#change-a-shipped-stack). |
| `.env.j2` | Renders it to `.env`, mode 0600, where Compose reads `${NAME}` values. A preview never shows its content. |
| `compose.yml.j2` | Renders it in place of a plain `compose.yml`, for mounts or labels that follow a setting. |
| `dump.sh` | Installs it as the database dump run before every backup. |
| (start) | `docker compose up -d`, with a build when the file has `build:`. |
| `setup.yml` | Runs its tasks after the start, for an app configured through its API. |
| `backup-exclude.j2` | Read by the `backup` role: paths the backup leaves out. |
| `oidc-client.yml.j2` | Read by the `tinyauth` stack: makes the app a sign-in client. |
| `remove.yml` | Runs when the stack has left `stacks`, before its containers stop, to clean up what it keeps outside its folder (DNS records). Keep the folder in `config/stacks/` until that deploy. |

## Add an app

The template `config.example/stacks/example` is a working stack: a small web app with a data folder, a private web name behind the Tinyauth login and a Homepage tile.

1. Copy the template under the app's name. A shipped stack of the same name wins, so pick another.

   ```bash
   mkdir -p config/stacks                                    # from the repo root
   cp -R config.example/stacks/example config/stacks/myapp   # -R: the whole folder, the hidden .env.j2 included
   ```

2. In `config/stacks/myapp/`, replace `example` with `myapp` in all three files (`EXAMPLE` with `MYAPP`, `Example` with the app's name). A name with a hyphen (`my-app`) keeps the hyphen in the folder and container names and takes an underscore in settings (`my_app_data_dir`).
3. In `compose.yml`, set the app's image with a pinned version, the port in `caddy.reverse_proxy` and the path its data is mounted at. Then fit the stack to the app with the sections below.
4. Add `myapp` to the host's `stacks` in `config/host_vars/pinas/vars.yml`, after `caddy` and `tinyauth`.
5. Preview it, then deploy it:

   ```bash
   just preview myapp   # shows the files that would change; a new stack's containers are not started in a preview
   just deploy myapp    # copies the folder, renders .env, runs docker compose up -d
   ```

To stop it, take it out of `stacks` and deploy ([deploy.md](./deploy.md#switch-a-part-off)).

## Add settings and secrets

Any Ansible setting can be used in `.env.j2`, such as `{{ timezone }}` or `{{ inventory_hostname }}` (the host's name). Name a line after the setting it carries, in capitals (`MYAPP_PORT={{ myapp_port }}`), so one search finds every use.

- **A setting of your own** gets its default in `.env.j2`, as `{{ myapp_port | default(8080) }}`, and its value in a `vars.yml` in `config/`. `just settings` does not list it: the stack's `.env.j2` is the list.
- **A secret** goes in the vault (`just edit vault --host pinas`) as `vault_myapp_<what>`, a user name and its password together as `vault_myapp_user` and `vault_myapp_password`. The template's `.env.j2` and `compose.yml` each hold a commented-out line that passes one on: uncomment both. In `.env.j2` the value is in single quotes, because Compose reads `$` in an unquoted value as a variable. In `compose.yml`, `${MYAPP_PASSWORD:?}` stops the deploy when `.env` has no value. Never write a secret in `compose.yml`: a preview prints that file.
- **A value the app makes at its first start** (an API key): deploy, copy it from the app into the vault, and deploy the stacks that read it.
- **A check** goes in `before.yml`, as `ansible.builtin.assert` with a `fail_msg` that says what to set, so the app never starts half-configured.

## Give it a web name and a login

As copied, the template serves the app at `myapp.<first private domain>` behind the Tinyauth login, with no host port. That fits an app with no login of its own. [web-access.md](./web-access.md#choose-how-to-expose-an-app) explains the names, the networks, host ports and public names; [login.md](./login.md) the login.

For an app with its own login, change these lines and delete `before.yml`, which only checks that Tinyauth comes first:

```yaml
# compose.yml
    labels:
      caddy: ${CADDY_HOST:?}
      caddy.reverse_proxy: myapp:8080   # and no `caddy.import: tinyauth_forwarder` line
networks:
  default:
    name: ${DOCKER_NETWORK:?}           # the network every app shares, in place of ${LOGIN_NETWORK:?}
    external: true
```

```
# .env.j2, in place of the LOGIN_NETWORK line
DOCKER_NETWORK={{ docker_network }}
```

- **A host port** (`ports:` in `compose.yml`) skips Caddy and Tinyauth, so publish one only for an app with its own login. `just settings port` lists the ports the shipped stacks use.
- **No web page** (an agent, a worker): delete the `caddy` and `homepage` labels and the `CADDY_HOST` line. An app that must see the host's own network takes `network_mode: host` and no `networks:` block, as in `ansible/stacks/homebridge/compose.yml`.
- **No Homepage tile:** delete the `homepage.*` labels.

An app behind Tinyauth that also has a login of its own asks you to sign in twice. Take the first that fits:

1. It speaks OpenID Connect: keep its own login as above and add an `oidc-client.yml.j2` (copy `ansible/stacks/gitea/oidc-client.yml.j2`: `name`, `secret`, `redirect_uris`, which must match the app's exactly). The client id is the stack's name and the issuer is `{{ tinyauth_url }}`.
2. It trusts a proxy's user header: it reads the name from `Remote-User`, as Dozzle does.
3. Its login can be switched off: every user then shares one account in the app, as in Dockge.

Keep the template's name, `<stack>.<first private domain>`: the login knows an app behind it by that name, and closes a name it does not know. To let in only some users, see [login.md](./login.md#decide-who-may-open-an-app).

## Keep its data backed up

What the backup covers, and the check that stops a deploy for a `_DIR` folder outside it, are in [backups.md](./backups.md). A stack follows the rules like this:

- Every folder the app writes to is a line of `.env.j2` whose name ends in `_DIR`, mounted in `compose.yml`. Put small, busy data under `fast_appdata_dir` and bulk data under `primary_appdata_dir` ([drives.md](./drives.md)).
- Never mount `./something` for data: it is inside `/opt/services/<name>`, which is deleted when the stack leaves `stacks`. A named Docker volume is outside every backed-up path: use one only for data the app can fetch or build again.
- Docker creates a missing folder owned by root. For an app that runs as another user, create the folder in `before.yml` with its owner.
- A running database cannot be backed up by copying its files. Add a `dump.sh` that writes a file named `<stack>-<date>...` into the folder it gets as `$1`; the backup keeps the last three (`ansible/stacks/gitea/dump.sh`).
- List live or rebuildable paths (the database files the dump covers, a cache) in `backup-exclude.j2`, one per line, with a `#` line saying why (`ansible/stacks/immich/backup-exclude.j2`).

```bash
just deploy backup,myapp   # backup: writes the exclude lists and checks coverage; myapp: installs dump.sh
```

## Send alerts from it

Add a setting `myapp_alert_to` to the host's `vars.yml`, naming an entry of `ntfy_destinations` ([alerts.md](./alerts.md)). Every setting ending in `_alert_to` gets an entry in `alert_targets`, so `.env.j2` reads the address and token there:

```
NTFY_URL={{ alert_targets.myapp.url }}
NTFY_TOKEN='{{ alert_targets.myapp.token }}'
```

Both are empty when the setting is `""`. `ansible/stacks/scrutiny/.env.j2` builds the Shoutrrr form of the address (`ntfy://...`) that many apps ask for.

## Run it on several hosts

List the stack in the `stacks` of each host that runs it. An app with a hub and agents is two stacks: `myapp` in one host's `stacks`, `myapp-agent` in every host's. Write the hub's address once, as a setting of your own in `config/group_vars/all/vars.yml`, and read it in the agent's `.env.j2`. The hub's `hostvars` show only values set in `config/`, never another host's defaults.

## Change a shipped stack

Put a `compose.override.yml` in `config/stacks/<shipped name>/`. Compose merges it over the shipped `compose.yml`: an environment variable, a mount, a port or a label, without copying the stack. Delete the file and deploy to undo it.

## Keep stacks elsewhere

- **The app's code in a git repository:** build it from a pinned commit, as `build: https://github.com/you/app.git#<commit>` in `compose.yml`, or clone it in `before.yml` with `ansible.builtin.git` and use `build: ./src`. A deploy then changes nothing until you change the commit.
- **Your stacks in a repository of their own:** set `stacks_owner_dir` in `config/group_vars/all/vars.yml` to its checkout.

## Add an Ansible role

For something on the host itself (a package, a system setting, a timer). Copy the shape of `ansible/roles/zram/`: a `<name>_enabled: false` default with a comment above it, and tasks that set up when it is on and remove what they wrote when it is off. Import it in `ansible/site.yml` with a tag of its name, then `just preview <name>`.

## Ship a stack in this repo

Create `ansible/stacks/<name>/` like the template, with every setting in a `# --- <name> ---` section of `ansible/roles/stacks/defaults/main.yml` (a comment above each, no `| default()` in `.env.j2`), a `README.md` and a row in `ansible/stacks/README.md`. Then run the checks:

```bash
just check       # see below
just platforms   # every pinned image has arm64 and x64 builds; needs Docker and a network
```

## What just check runs

`just check` runs five private recipes in order; run one alone as `just _lint`.

- `_lint`: ansible-lint, shellcheck, ruff.
- `_syntax`: `site.yml` parses.
- `_vars`: no setting has a default in two roles; every `vault_*` name in use is in a `config.example` vault; every setting with no default is in a `config.example` vars file.
- `_links`: every `file.md#heading` reference in a doc, comment or message names a heading that exists.
- `_test`: renders every template with the example values, runs the `tests/test_*.py` scripts, and has Compose check each shipped stack and the template (needs the Docker CLI). A stack fails when it mounts a writable folder with no `_DIR` line or keeps data in a named volume.

## If it breaks

### `required variable MYAPP_... is missing a value`

`compose.yml` reads a `${NAME:?}` that `.env.j2` does not set. Add the line to `.env.j2`.
