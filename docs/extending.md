# Extending

Add an app as a stack (your own, or shipped in this repo), change a shipped stack, or add a host role. Switch: the stack's name in a host's `stacks`; `just settings <stack>` prints a shipped stack's settings. Needs: `caddy` and `tinyauth` for an app behind the login.

## How it works

A stack is a folder named after the app, holding a Compose file. The folder name is the stack's name, its tag for `just deploy`, and its folder on the host, `/opt/stacks/<name>`.

A deploy renders the stack's `.env.j2` into `.env` (mode 0600) with your settings and secrets, copies the folder to the host, and runs `docker compose up -d`. Compose fills each `${NAME}` in the Compose file from `.env`. Container labels do the rest: `caddy*` labels give the app its web name, `homepage.*` labels its tile.

Your own stacks live in `config/stacks/<name>/`; the shipped ones in `ansible/stacks/<name>/` ([index](../ansible/stacks/README.md)).

## Add a stack

The template `config.example/stacks/example` is a working stack: a small web app behind the login, with a data folder and a Homepage tile.

| | Your own | Shipped in this repo |
|---|---|---|
| Folder | `config/stacks/<name>/` | `ansible/stacks/<name>/` |
| A setting's default | in `.env.j2`: `{{ myapp_port \| default(8080) }}` | in `ansible/roles/stacks/defaults/main/<name>.yml`, with a comment above it; `.env.j2` has no `default()` |
| Also | | a `README.md` (Turn it on, Data, Settings worth knowing, If it breaks) and a row in [the index](../ansible/stacks/README.md) |

1. Copy the template under the app's name (a shipped stack wins over one of yours with the same name):

   ```bash
   cp -R config.example/stacks/example config/stacks/myapp   # or ansible/stacks/myapp; -R copies the hidden .env.j2 too
   ```

2. Replace `example` with `myapp` in its files (`EXAMPLE` with `MYAPP`). A settings name takes `_` where the stack name has `-`.
3. Put in the app's services, from its own Compose example: [Start from the app's own Compose file](#start-from-the-apps-own-compose-file).
4. [Choose how people sign in](#choose-how-people-sign-in).
5. Add `myapp` to the host's `stacks` in `config/host_vars/pinas/vars.yml` (anywhere before `homepage`, which stays last), then preview and deploy:

   ```bash
   just preview caddy,tinyauth,myapp            # the files that would change; a preview starts no new container
   just deploy caddy,tinyauth,myapp,homepage    # caddy joins its network; tinyauth opens the new name; homepage reads the new tile
   ```

   Every deploy also updates what the backup copies and leaves out.

A shipped stack also runs `just check` ([Check a change](#check-a-change)) and `just platforms` (every pinned image has arm64 and x64 builds; needs Docker).

## Start from the app's own Compose file

Most apps publish an example `docker-compose.yml`. Keep its services and change these parts:

| In the app's example | In the stack |
|---|---|
| `image: app:latest` | a pinned version, `app:1.2.3`; services that must match (a hub and its agent) share one |
| `ports: - 8080:8080` | no `ports:` behind the login; the port goes in `caddy.reverse_proxy: myapp:8080` |
| `./data:/data`, or a named volume for data | `${MYAPP_DATA_DIR:?}:/data`, with `MYAPP_DATA_DIR` in `.env.j2` ([data](#keep-its-data-backed-up)) |
| a setting in `environment:` | a line in `.env.j2` read as `${NAME}`, when you may want to change it |
| a password or token | the vault ([settings and secrets](#add-settings-and-secrets)) |
| a host port the app must publish (a game server) | `ports:` with the number in `.env.j2`; `just settings port` lists the shipped stacks' ports |
| `network_mode: host` (it reads the host's own network) | keep it, with no `networks:` block (`ansible/stacks/homebridge/compose.yml`) |
| no web page (an agent, a worker) | no `caddy` or `homepage` labels |
| a value you copy from the app after its first start (a key, a token) | the app's own way to set it before the start, when it has one: an environment variable (`ansible/stacks/garage/compose.yml`), or a config file `before.yml` renders (`ansible/stacks/copyparty/before.yml`). Otherwise the vault, after a first deploy. |

## Choose how people sign in

What the app does about logins decides its network, its labels and who may open it. Take the first row that fits:

| The app | Do | Example |
|---|---|---|
| Has no login, or can trust the proxy's user (a header such as `Remote-User` or `Remote-Email`), or can sign everyone in as one account | Keep the template as it is: behind the login, on its own network with Caddy, no port. Switch the app's own login off, or point it at the header. | Dozzle (`Remote-User`), Dockge (one account), Glances (no login) |
| Has accounts of its own | Its own login, on every private domain: the code below. Add "Sign in with Tinyauth" if it speaks OpenID Connect. | Gitea, Immich |
| Has accounts of its own you cannot switch off, and must not be open to everyone on the tailnet | Keep the template; people sign in twice, at Tinyauth and then in the app. | Crafty |

**Behind the login:**

- Tinyauth decides who may open it, from `app_users` ([login.md](./login.md#decide-who-may-open-an-app)).
- Its name must be `<stack>.{{ login_domain }}`, as in the template's `.env.j2`: the name its rule is written for when `tinyauth` is deployed.
- Never publish a port. A port skips the login, and an app that trusts a header would believe anyone who sends one.
- Tinyauth sends four headers: `Remote-User`, `Remote-Name`, `Remote-Email` (the user's `email`, or `<user>@<the parent of tinyauth_url>`) and `Remote-Groups` (a provider login's groups; empty for a password login).

**Its own login**: in `compose.yml` import `strip_login_cookie` instead of `tinyauth_forwarder`, so the app never gets the Tinyauth session your browser sends to every name ([login.md](./login.md#how-it-works)), and use the network every app shares:

```yaml
# compose.yml
    labels:
      caddy: ${CADDY_HOSTS:?}            # every private domain
      caddy.reverse_proxy: myapp:8080
      caddy.import: strip_login_cookie
networks:
  default:
    name: ${DOCKER_NETWORK:?}
    external: true
```

```
# .env.j2, in place of the LOGIN_NETWORK and CADDY_HOST lines
DOCKER_NETWORK={{ docker_network }}
CADDY_HOSTS={{ caddy_private_domains | prefix_each('myapp.') | join(' ') }}
```

To add "Sign in with Tinyauth", copy `ansible/stacks/gitea/oidc-client.yml.j2` (`name`, `secret`, `redirect_uris`, which must match the app's exactly). The client id is the stack's name and the issuer `{{ tinyauth_url }}`. Tinyauth signs in every user to such an app, so to limit it, pass `app_access.myapp` (the users who may open it) to the app.

## Add settings and secrets

`.env.j2` can read any setting (`just settings` lists them), such as `{{ timezone }}` or `{{ inventory_hostname }}`. Name a line after its setting, in capitals (`MYAPP_PORT={{ myapp_port }}`), and a value worked out in the file `MYAPP_<WHAT>`.

- **A setting:** its default is written as the table in [Add a stack](#add-a-stack) says; its value goes in a `vars.yml` in `config/`.
- **A secret:** in the vault as `vault_myapp_<what>`, a user name and its password together (`vault_myapp_user`, `vault_myapp_password`). A login for Copyparty or ntfy is a [`vault_users`](./login.md#add-a-user-or-change-a-password) entry instead, read as `vault_users.myapp.password`. In `.env.j2` write it in single quotes (`MYAPP_PASSWORD='{{ vault_myapp_password }}'`), because Compose reads a bare `$` as a variable. A shipped stack adds the name to `config.example/host_vars/pi/vault.yml` with a value such as `change-me-generate-with-openssl-rand-base64-24`, which `just setup` replaces with a random one; any other value it leaves to the owner. Never write a secret in `compose.yml`: a preview prints it.
- **A check** (one setting needs another, or another stack): in `before.yml`, an `ansible.builtin.assert` whose `fail_msg` says what to set. `has_private_names` is true when Caddy serves https names on the host. A missing vault name needs no check, as Ansible's error names it, unless a task with `no_log` reads it first and hides that error.

## Keep its data backed up

- Every folder the app writes to is a `.env.j2` line ending in `_DIR`, mounted in the Compose file. Small, busy data goes under `fast_appdata_dir`, bulk data under `primary_appdata_dir` ([drives.md](./drives.md)). A deploy that includes `backup` stops for a `_DIR` folder the backup does not cover ([backups.md](./backups.md)).
- Never keep data in `./something` (inside `/opt/stacks/<name>`, deleted with the stack) or a named volume (outside every backup). A named volume is only for what the app makes again, listed with its reason in `ansible/tests/stack_render.yml`.
- Docker creates a missing folder owned by root. For an app that runs as another user, create it in `before.yml` with its owner.
- A database is backed up by a dump, not its files: a `dump.sh` writes one kind of file, `<stack>-<date>...`, into the folder it gets as `$1` (`ansible/stacks/gitea/dump.sh`); the newest 3 files whose names start with `<stack>-` are kept, so no other stack with a dump may be named `<stack>-<word>`. List the live files in `backup-exclude.j2`, one per line, with a `#` line saying why.

## Give it a Homepage tile

A tile comes from the container's `homepage.*` labels and shows after the next deploy of `homepage` ([Homepage](../ansible/stacks/homepage/README.md)).

```yaml
      homepage.group: ${HOST:?}           # one group per host
      homepage.name: My App
      homepage.icon: myapp                # a name from github.com/homarr-labs/dashboard-icons, or mdi-<icon>, si-<icon>
      homepage.href: https://${CADDY_HOST}
      homepage.description: What it does
```

## Send alerts from it

Add a setting `myapp_alert_to` naming an entry of `ntfy_destinations` ([alerts.md](./alerts.md)); `.env.j2` then reads `{{ alert_targets.myapp.url }}` and `'{{ alert_targets.myapp.token }}'`, both empty when the setting is `""`. `ansible/stacks/scrutiny/.env.j2` builds the `ntfy://...` form many apps ask for.

## Run it on several hosts

List the stack in each host's `stacks`. An app with a hub and agents on other hosts is two stacks, `myapp` and `myapp-agent`; write the hub's address once in `config/group_vars/all/vars.yml`. A host sees another host's values only when they are set in `config/`, never its defaults.

## Change a shipped stack

`just settings <stack>` prints the settings this repo has for a stack, not every option of the app. When one fits, set it in a `vars.yml`. For any other option, look it up in the app's own docs and put it in a `compose.override.yml` in `config/stacks/<shipped name>/`. Compose merges it over the shipped file, so write only what you add or change: an environment variable, a mount, a port, a label.

```yaml
# config/stacks/dozzle/compose.override.yml
services:
  dozzle:                    # the service's name in the shipped Compose file
    environment:
      DOZZLE_LEVEL: debug    # a variable from the app's own docs
```

Deploy the stack to apply it, on every host that runs it. To undo it, delete the file and deploy. An app that saves its variables keeps the old value: [Gitea](../ansible/stacks/gitea/README.md#change-any-gitea-option) does.

## Keep stacks elsewhere

- **Code in a git repository:** `build: https://github.com/you/app.git#<commit>` in `compose.yml`, so a deploy changes nothing until you change the commit. A branch name in place of the commit (`#main`) builds the branch's latest commit at every deploy: no edit to update, but no pin to go back to, and a deploy needs the repository reachable.
- **Code in a private repository:** Compose cannot pass a token, so the stack's `before.yml` clones it with the token from the vault, and `compose.yml` builds `./src`. The token goes in git's environment as a header, so it is written to no file and no command line:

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

Read a stack someone else wrote before you list it: its `before.yml`, `setup.yml` and `remove.yml` run as root on the host, and its templates render on your laptop with the vault open.

## Add an Ansible role

For something on the host itself (a package, a system setting, a timer), copy the shape of `ansible/roles/zram/`: a `<name>_enabled: false` default with a comment, and a `tasks/main.yml` that imports `install.yml` when it is on and `remove.yml`, which removes what `install.yml` wrote, when it is off. Import it in `ansible/site.yml` with a tag of its name.

A value worked out from settings is one `{{ }}` expression in the role's `vars/main.yml`. When it takes a loop to build, write it as a Python function in `ansible/filter_plugins/worked_out.py` and call it there as a filter, as `drive_mounts` does in `ansible/roles/storage/vars/main.yml`.

## The files a stack can hold

Only the Compose file is required. A deploy handles them in this order (`ansible/roles/stacks/tasks/stack.yml`):

| File | What the deploy does with it |
|---|---|
| `before.yml` | Runs its tasks first: checks, data folders, a file the app reads at its start. `stack_dest` is the folder on the host, `stack_src` the one on the laptop. |
| `check.yml` | Not run by itself: `before.yml` imports it, so the tests can run the checks alone. |
| `tasks/` | Not run by itself and not copied: more task files, which `before.yml`, `setup.yml` or `remove.yml` import (`ansible/stacks/cloudflared/`). |
| `compose.yml`, other files | Copies them. A `*.j2` is never copied as it is. |
| `.env.j2` | Renders it to `.env`, mode 0600; a preview never shows it. It reads settings only: the backup check renders it before `before.yml` runs. |
| `compose.yml.j2` | Renders it in place of `compose.yml`, for mounts or labels that follow a setting (`ansible/stacks/glances/compose.yml.j2` mounts the drives). Like `.env.j2`, it reads settings only. |
| `dump.sh` | Installs it as the dump run before every backup. |
| (start) | `docker compose up -d`, building when the file has `build:`. |
| `setup.yml` | Runs its tasks after the start, for an app configured through its API, or restarted for a changed file (`ansible/stacks/garage/setup.yml`). |
| `backup-exclude.j2`, `oidc-client.yml.j2` | Read by the backup and by Tinyauth. |
| `remove.yml` | Runs when the stack leaves `stacks`, before it stops, to clean up what it keeps outside its folder. Keep the stack's folder until that deploy. |

A deploy copies and never prunes: a file you delete or rename in the stack's folder stays in `/opt/stacks/<name>` (a renamed `.env.j2` leaves its old `.env`, secrets included). Delete it there, or take the stack out of `stacks` and put it back.

## Check a change

`just check` runs `_lint`, `_syntax`, `_vars`, `_links` and `_test`; the `justfile` comment above each says what it checks, and `just _lint` runs one alone. `_test` renders every shipped stack and the template, and fails one that mounts a writable folder with no `_DIR` line or keeps data in a named volume.

## If it breaks

### `required variable MYAPP_... is missing a value`

The Compose file reads a `${NAME:?}` that `.env.j2` does not set. Add the line.

### `<stack> is served behind the Tinyauth login: the host needs the caddy and tinyauth stacks`

`.env.j2` uses `login_domain` on a host without `caddy`, `tinyauth` or a `caddy_private_domains` entry. Add them, or give the app [its own login](#choose-how-people-sign-in).
