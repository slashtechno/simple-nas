# Extending

Add an app of your own as a stack, change a shipped stack, or add a host role. Your stacks live in `config/stacks/<name>/` and sync with the rest of `config/` ([config.md](./config.md)); the shipped ones are in `ansible/stacks/<name>/` ([index](../ansible/stacks/README.md)).

## Add an app

The template `config.example/stacks/example` is a working stack that `just check` renders: a small web app with a data folder, a private web name behind the Tinyauth login and a Homepage tile.

1. Copy the template under the app's name. The folder name is the stack's name and its tag for `just deploy`. A shipped stack of the same name wins, so pick another.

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

To stop it, take it out of `stacks` and deploy ([deploy.md](./deploy.md)).

## The files of a stack

Only `compose.yml` (or `compose.yml.j2`) is required. On the host the stack is the folder `/opt/services/<name>`. A deploy handles the files in this order (`ansible/roles/stacks/tasks/stack.yml`).

| File | What a deploy does with it |
|---|---|
| `before.yml` | Runs these Ansible tasks first: checks, data folders, an app config file rendered from a template. `stack_src` is the stack's folder on the laptop, `stack_dest` the one on the host. |
| `compose.yml` and any other file or folder (a `Dockerfile`, an app's config) | Copies them to the host as they are. |
| `compose.override.yml`, in `config/stacks/<shipped name>/` | Copies it beside a shipped stack's `compose.yml` ([Change a shipped stack](#change-a-shipped-stack)). |
| `.env.j2` | Renders it to `.env`, mode 0600. Compose reads `${NAME}` values from it. A preview never shows its content. |
| `compose.yml.j2` | Renders it to `compose.yml`, in place of a plain one, for a stack whose mounts or labels follow a setting. |
| any other `*.j2` | Nothing: a template for your `before.yml` or `setup.yml` to render. |
| `dump.sh` | Installs it as the stack's database dump, run before every backup ([Keep its data backed up](#keep-its-data-backed-up)). |
| (start) | Runs `docker compose up -d`, building first when the compose file has a `build:` line. |
| `setup.yml` | Runs these tasks after the start, for an app configured through its API or command line. |
| `backup-exclude.j2` | Read by the `backup` role, not by this deploy: paths the backup leaves out. |
| `oidc-client.yml.j2` | Read by the `tinyauth` stack: makes the app a client that signs in through Tinyauth ([login.md](./login.md)). |
| `remove.yml` | Runs when the stack has left `stacks`, before its containers stop, to clean up what it keeps outside the host (DNS records). Keep the stack's folder in `config/stacks/` until that deploy. |
| `README.md` | Nothing: your notes. |

In `before.yml`, stop a deploy with `ansible.builtin.assert` and a `fail_msg` that says what to set, so the app never starts half-configured. `ansible/stacks/garage/before.yml` renders a config file; `ansible/stacks/immich/setup.yml` calls an API.

## Settings and secrets

Any Ansible setting can be used in `.env.j2`: `{{ timezone }}`, `{{ fast_appdata_dir }}`, `{{ inventory_hostname }}` (the host's name). `just settings` lists the shipped ones. Name a line after the setting it carries, in capitals (`MYAPP_PORT={{ myapp_port }}`), so one search finds every use.

- **A setting of your own** gets its default in `.env.j2`, as `{{ myapp_port | default(8080) }}`. Set it in `config/host_vars/<host>/vars.yml` for one host, or in `config/group_vars/all/vars.yml` for all. `just settings` does not list your own settings: the stack's `.env.j2` is their list.
- **A secret** goes in the vault as `vault_myapp_<what>`, a user name and its password together as `vault_myapp_user` and `vault_myapp_password`:

  ```bash
  just edit vault --host pinas   # --host: this host's vault; --all: the vault every host shares
  ```

  The template's `.env.j2` and `compose.yml` each hold a commented-out line that passes one on: uncomment both. In `.env.j2` the value is in single quotes, because Compose reads `$` in an unquoted value as a variable. In `compose.yml`, `${MYAPP_PASSWORD:?}` stops the deploy when `.env` has no value. Never write a secret in `compose.yml`: a preview prints that file.
- **A value the app makes at its first start** (an API key, a public key other hosts need): deploy, copy it from the app into the vault, and deploy the stacks that read it.

## Give it a web name and a login

As copied, the template serves the app at `myapp.<first private domain>` behind the Tinyauth login, on the Docker network only Caddy shares, with no host port. That fits an app with no login of its own. [web-access.md](./web-access.md) explains the names, the networks and the tunnel; [login.md](./login.md) the login.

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

- **A host port** (`ports:` in `compose.yml`) answers on every address of the host and skips Caddy and Tinyauth, so publish one only for an app with its own login. It must be free: `just settings port` lists the ports the shipped stacks use.
- **A public name** is an entry in `cloudflared_ingress` with `service: http://<container name>:<port>`. The tunnel reaches only apps on `${DOCKER_NETWORK}`.
- **No web page** (an agent, a worker): delete the `caddy` and `homepage` labels and the `CADDY_HOST` line. An app that must see the host's own network takes `network_mode: host` and no `networks:` block, as in `ansible/stacks/homebridge/compose.yml`.
- **A Homepage tile** comes from the `homepage.*` labels. Delete them for no tile.
- **Clients that cannot open a login page** (phone apps, git, WebDAV, webhooks) get a 401 from Tinyauth: give such an app its own login.

An app behind Tinyauth that also has a login of its own asks you to sign in twice. Take the first that fits:

1. It speaks OpenID Connect: keep its own login as above and add an `oidc-client.yml.j2` (copy `ansible/stacks/gitea/oidc-client.yml.j2`). The client id is the stack's name and the issuer is `{{ tinyauth_url }}`.
2. It trusts a proxy's user header: it reads the name from `Remote-User`, as Dozzle does.
3. Its login can be switched off: every user then shares one account in the app, as in Dockge.

`service_users` limits an app to some Tinyauth users only when the stack's `.env.j2` reads `service_users.myapp` and the app enforces the list ([login.md](./login.md)).

## Keep its data backed up

The rules of what the backup covers are in [backups.md](./backups.md). A stack follows them like this:

- Every folder the app writes to is a line of `.env.j2` whose name ends in `_DIR`, mounted in `compose.yml`. Put small, busy data under `fast_appdata_dir` and bulk data under `primary_appdata_dir` ([drives.md](./drives.md)). With local backups on, the `backup` role stops a deploy when such a folder is outside every backed-up path.
- Never mount `./something` for data. It is inside `/opt/services/<name>`, which is deleted when the stack leaves `stacks`.
- Docker creates a missing folder owned by root. For an app that runs as another user, create the folder in `before.yml` with its owner.
- A running database cannot be backed up by copying its files. Add a `dump.sh` that writes a file named `<stack>-<date>...` into the folder it gets as `$1`; the backup keeps the last three. `ansible/stacks/gitea/dump.sh` is a short example.
- List live or rebuildable paths (the database files the dump covers, a cache) in `backup-exclude.j2`, one per line, with a `#` line saying why. `ansible/stacks/immich/backup-exclude.j2` is an example.
- A named Docker volume is outside every backed-up path. Use one only for data the app fetches or builds again.

The `backup` role reads `backup-exclude.j2` and runs the coverage check, so deploy it together with the stack after changing either:

```bash
just deploy backup,myapp   # backup: writes the exclude lists and checks coverage; myapp: installs dump.sh
```

## Send alerts from it

Add a setting `myapp_alert_to` to the host's `vars.yml`, naming an entry of `ntfy_destinations` ([alerts.md](./alerts.md)). Every setting ending in `_alert_to` gets an entry in `alert_targets`, so `.env.j2` reads the address and token there:

```
NTFY_URL={{ alert_targets.myapp.url }}
NTFY_TOKEN='{{ alert_targets.myapp.token }}'
```

Both are empty when the setting is `""`. `ansible/stacks/scrutiny/.env.j2` builds the Shoutrrr form of the address (`ntfy://...`) that many apps ask for. An app that sets alerts up in its web page needs no setting: type the destination's address in there.

## Run it on several hosts

List the stack in the `stacks` of each host that runs it; `just deploy myapp` then deploys it on all of them, and `--limit pinas` on one. A host's own values go in its `vars.yml` and its vault.

An app with a central part and a part on every host (a hub and its agents) is two stacks: `myapp` in one host's `stacks` and `myapp-agent` in every host's. An agent reaches the hub at its Caddy name, or at `<hub host>:<port>` when the hub publishes a host port. Write that address once, as a setting of your own in `config/group_vars/all/vars.yml`, and read it in the agent's `.env.j2`. Reading it from the hub's `hostvars` works only for a value set in `config/`: another host's defaults are not visible there.

## Change a shipped stack

Put a `compose.override.yml` in `config/stacks/<shipped name>/`. Compose merges it over the shipped `compose.yml`: an environment variable, a mount, a port or a label, without copying the stack. Delete the file and deploy to undo it.

## Keep stacks elsewhere

- **The app's code in a git repository:** build it from a pinned commit, as `build: https://github.com/you/app.git#<commit>` in `compose.yml`, or clone it in `before.yml` with `ansible.builtin.git` and use `build: ./src`. A deploy then changes nothing until you change the commit.
- **Your stacks in a repository of their own:** set `stacks_owner_dir` in `config/group_vars/all/vars.yml` to its checkout. `just deploy <name>` knows only the stack names in `config/stacks/`, so deploy such a stack with `just deploy stacks`.

## Add an Ansible role

For something on the host itself (a package, a system setting, a timer):

1. Create `ansible/roles/<name>/defaults/main.yml` with `<name>_enabled: false` and a comment above it, and `tasks/main.yml` with two branches: set up when the switch is on, remove the files it wrote when it is off. A host where it never ran must show no change. `ansible/roles/zram/` is a short example.
2. Import it in `ansible/site.yml` with a tag of its name, beside the other host roles.
3. Turn it on in a host's `vars.yml`, then `just preview <name>` and `just deploy <name>`.

## Ship a stack in this repo

For a stack meant for everyone who uses the repo:

1. Create `ansible/stacks/<name>/` like the template, with no `| default()` in `.env.j2`.
2. Add a `# --- <name> ---` section to `ansible/roles/stacks/defaults/main.yml` with every setting the stack reads and a comment above each. `just settings` reads them there.
3. Add a `README.md` in the shape of the others and a row in `ansible/stacks/README.md`.
4. Run the checks:

   ```bash
   just check       # see below
   just platforms   # every pinned image has arm64 and x64 builds; needs Docker and a network
   ```

## What just check runs

`just check` runs five private recipes in order; run one alone as `just _lint`.

- `_lint`: ansible-lint, shellcheck on `roles/*/files/*.sh`, ruff on the shipped Python.
- `_syntax`: `site.yml` parses.
- `_vars`: no setting has a default in two roles; every `vault_*` name in use is in a `config.example` vault; every setting with no default is in a `config.example` vars file.
- `_links`: every `file.md#heading` reference in a doc, comment or message names a heading that exists.
- `_test`: renders every template with the example values, runs the `tests/test_*.py` scripts, and has Compose check each shipped stack and the template (needs the Docker CLI). A stack fails when it mounts a writable folder with no `_DIR` line or keeps data in a named volume.

## If it breaks

### No tag 'myapp' in site.yml

`just deploy <name>` takes the name of a folder in `ansible/stacks/` or `config/stacks/`. Check the spelling. For a stack in another `stacks_owner_dir`, see [Keep stacks elsewhere](#keep-stacks-elsewhere).

### required variable MYAPP_... is missing a value

`compose.yml` reads a `${NAME:?}` that `.env.j2` does not set. Add the line to `.env.j2`.

### These data directories are outside every path in restic_local_rules

A `_DIR` folder is on a path the local backup does not copy. Move it under `fast_appdata_dir` or `primary_appdata_dir`, or follow [backups.md](./backups.md) to add or leave out the path.
