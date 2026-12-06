# Extending

Every app is a **stack**: a folder with a Docker Compose file and its settings. Your own go in `config/stacks/<name>/`; the
ones this repo ships are in `ansible/stacks/<name>/`. A host runs the stacks its `stacks` setting lists.

## Add an app

1. Copy the template and rename it:

   ```bash
   mkdir -p config/stacks                                    # from the repo root
   cp -R config.example/stacks/example config/stacks/myapp   # -R: the whole folder
   ```

2. In `config/stacks/myapp/`, replace `example` with `myapp` in every file (and `EXAMPLE` with `MYAPP`, `Example` with its name), and put your app's image (with a pinned
   version) and its options in `compose.yml`. Each part of the template is explained in the sections below.
3. Add `myapp` to the host's `stacks` in `config/host_vars/<host>/vars.yml`, after `caddy` and `tinyauth`.
4. Preview it, then deploy it (in `ansible/`):

   ```bash
   just preview myapp   # shows what would change; changes nothing
   just deploy myapp    # copies the folder, renders .env, runs docker compose up -d
   ```

Your stack is synced to your other laptops with the rest of `config/` ([operate.md](operate.md#secrets-and-syncing-config)).
To stop it, see [operate.md](operate.md#stop-a-stack).

<details><summary>What a deploy does with the folder</summary>

On the host the stack's folder is `/opt/services/<name>` (`services_dir`), so its Compose project is named after it. A deploy:

1. runs `before.yml`, if there is one;
2. copies every file except `*.j2`, `before.yml`, `setup.yml`, `dump.sh` and `README.md`;
3. renders `.env.j2` to `.env` (mode 0600) and `compose.yml.j2`, if present, to `compose.yml`;
4. installs `dump.sh` as the stack's database dump;
5. runs `docker compose up -d` (building first when `compose.yml` has a `build:` line);
6. runs `setup.yml`, if there is one.

`ansible/roles/stacks/tasks/stack.yml` is the whole of it.
</details>

## Settings and secrets

Compose reads `${NAME}` values from `.env`, which Ansible renders from `.env.j2`. Any Ansible setting can be used there
(`just settings` lists them all), for example `{{ timezone }}` or `{{ fast_appdata_dir }}`. Name a line after the
setting it carries, in capitals (`MYAPP_PORT={{ myapp_port }}`), so one search finds every place it is used.

- **A setting of your own:** give it a default in `.env.j2`, such as `{{ myapp_port | default(8080) }}`, and set it per host in
  `config/host_vars/<host>/vars.yml` when one host needs another value.
- **A secret:** run `just edit vault` (or `just edit vault --host <host>` for one host), add `vault_myapp_password: ...`, and
  pass it on in `.env.j2`:

  ```
  MYAPP_PASSWORD='{{ vault_myapp_password }}'
  ```

  Then hand it to the container in `compose.yml`, under `environment:`, with the name the app expects on the left:

  ```yaml
  environment:
    APP_PASSWORD: ${MYAPP_PASSWORD:?}   # :? stops the deploy when .env has no value
  ```

  Keep secrets out of `compose.yml`: it is shown in a preview's diff, `.env` is not.

<details><summary>Why single quotes</summary>

Compose reads `$` in `.env` as the start of a variable. Inside single quotes it is kept as written, which matters for password
hashes and random tokens.
</details>

## A web name and a login

The labels in the template's `compose.yml` give the app the name `myapp.<first of caddy_private_domains>` and put it behind
the Tinyauth login. Caddy reads them from the running container; nothing else needs changing.

- **An app with its own login** drops `caddy.import: tinyauth_forwarder` and joins `${DOCKER_NETWORK}` (pass
  `DOCKER_NETWORK={{ docker_network }}` in `.env.j2`) in place of `${LOGIN_NETWORK}`.
- **A public name** on the internet, signing in with Tinyauth's OIDC, and who may use what: [web-and-login.md](web-and-login.md).
- **A Homepage tile** comes from the `homepage.*` labels. Leave them out for no tile.

## Data folders and backups

Every folder the app writes to is a line of `.env` ending in `_DIR`, mounted in `compose.yml`. The backup checks that
each such folder is under a backed-up path, and a deploy stops when one is not ([backups.md](backups.md#choosing-what-is-backed-up)).
Never mount `./something` for data: it sits in `/opt/services/<stack>`, which is not backed up and is deleted by `just remove`.

- **A database** cannot be backed up by copying its files while it runs. Add a `dump.sh` that writes a dump into the folder
  it gets as `$1`; the backup runs it first. `ansible/stacks/gitea/dump.sh` is a short example.
- **Live or rebuildable data** (the database files the dump covers, a cache): list their paths in `backup-exclude.j2`, one per
  line, with a `#` comment saying why. `ansible/stacks/immich/backup-exclude.j2` is an example.
- **A named Docker volume** sits outside every backed-up path. Use one only for data that is rebuilt when missing.

## Alerts

To let the app send alerts to your phone, add a setting `myapp_alert_to: <name>` (a destination in `ntfy_destinations`,
[operate.md](operate.md#alerts)), then read its address and token in `.env.j2`:

```
NTFY_URL={{ alert_targets.myapp.url }}
NTFY_TOKEN={{ alert_targets.myapp.token }}
```

`alert_targets` has an entry for every setting ending in `_alert_to`. `ansible/stacks/scrutiny/.env.j2` shows an app that
wants the address in another format.

## Run on several hosts

List the stack in each host's `stacks`. `{{ inventory_hostname }}` in `.env.j2` is the host's name, and a host's own values go
in its `config/host_vars/<host>/vars.yml`. An app with a central part and a part on every host (a hub and its agents)
is two stacks: the hub on one host, the agent on all of them. The agent reaches the hub at its Caddy name, or at
`<hub host>:<port>` over Tailscale.

## Tasks before and after

- **`before.yml`:** Ansible tasks run before the stack starts: checks (the template's checks that Tinyauth comes first),
  folders the app needs with a given owner, an app config file rendered from a template. `stack_dest` is the stack's folder
  on the host.
- **`setup.yml`:** tasks run after it starts, for an app configured through its web API. `ansible/stacks/immich/setup.yml`
  is an example.

Stop a deploy with a clear message rather than let the app start half-configured:
`ansible.builtin.assert` with a `fail_msg` that says what to set.

## Change a shipped stack

Put a `compose.override.yml` in `config/stacks/<shipped name>/`. Compose merges it over the shipped `compose.yml`: add an
environment variable, a mount or a label without copying the stack. Remove the file and deploy to undo it.

## Ship a stack in this repo

For a stack meant for everyone who uses the repo, not only you:

1. Create `ansible/stacks/<name>/` like the template, but with no inline defaults in `.env.j2`.
2. Add a `# --- <name> ---` section to `ansible/roles/stacks/defaults/main.yml` with each setting the stack reads, a comment
   above each. That is where `just settings` finds them.
3. Add a `README.md` for anything the owner must do by hand, and a row in `ansible/stacks/README.md`.
4. Run `just check` (in `ansible/`): it renders every shipped stack and asks Compose to check it, and it stops on a writable
   mount without a `_DIR` line or data in a named volume. `just platforms` checks the image runs on arm64 and x64.

## Stacks kept elsewhere

- **The app's code in a git repository:** build it in `compose.yml` from a git URL (`build: https://github.com/you/app.git#<commit>`),
  or clone it in `before.yml` with `ansible.builtin.git` at a pinned commit and `build: ./src`. A pinned commit means a
  deploy changes nothing until you change it.
- **Your stacks in their own repository:** set `stacks_owner_dir` (in `config/group_vars/all/vars.yml`) to its checkout.
  `config/` itself can also be a private git repository.

## Your own Ansible role

For something on the host rather than in a container (a package, a system setting, a timer):

1. Create `ansible/roles/<name>/` with `defaults/main.yml` holding `<name>_enabled: false` (a comment above it) and
   `tasks/main.yml` with two branches: set up when the switch is on, remove the files it wrote when it is off. A host where
   it never ran must show no change. `ansible/roles/zram/tasks/main.yml` is a short example.
2. Import it in `ansible/site.yml` with a tag of its name, beside the other host roles.
3. Turn it on in a host's `vars.yml`, then `just preview <name>` and `just deploy <name>`.

## Deploy from CI

`config/` is not in git, so a CI job fetches it from the hosts. It needs `config/inventory.yml` (to find them), the vault
password, an SSH key the hosts accept and a way onto the tailnet, all as CI secrets. A GitHub Actions job:

```yaml
jobs:
  deploy:
    runs-on: ubuntu-latest
    defaults: {run: {working-directory: ansible}}
    steps:
      - uses: actions/checkout@v4
      - uses: tailscale/github-action@v3          # joins the tailnet with an OAuth client
        with:
          oauth-client-id: ${{ secrets.TS_OAUTH_CLIENT_ID }}
          oauth-secret: ${{ secrets.TS_OAUTH_SECRET }}
          tags: tag:ci
      - uses: astral-sh/setup-uv@v5
      - uses: extractions/setup-just@v2
      - run: uv tool install "ansible>=14,<15" && just deps
      - run: |
          install -D -m 600 /dev/stdin ../config/.vault-pass <<< "${{ secrets.VAULT_PASS }}"   # the vault password; -D: create config/
          install -m 600 /dev/stdin ../config/inventory.yml <<< "${{ secrets.INVENTORY }}"
          install -m 700 -d ~/.ssh && install -m 600 /dev/stdin ~/.ssh/id_ed25519 <<< "${{ secrets.SSH_KEY }}"
      - run: just deploy
```

`just deploy` pulls the rest of `config/` from the hosts first: with no earlier sync to compare against, it takes each
host's newest snapshot. The `INVENTORY` secret must be your `config/inventory.yml` exactly as it is, or the pull stops on
a conflict. Give the CI key and the Tailscale tag only the access a deploy needs.
