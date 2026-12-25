# Version B: direct

> **Status: one of several versions to compare.** Branch `version/b-direct`, which also holds the smaller host half of `version/host-trim`. Nothing here has run on a host. Delete this file once both hosts are moved.

## The idea

Everything about one app is written, as plain values, in its own `compose.yml`: version, port, memory limit, data folder, web name, network and the app's own options. YAML settings stay only where one short entry does work in several places (drives, people, which apps run, shared folders, tunnel hostnames, backups, host parts), and secrets stay in the vault. The deploy reads the Compose files with `docker compose config`, so the backup, the login rules and Caddy follow what they say and nothing is written twice.

The host half (drives, backups, encryption, alerts) keeps its Ansible roles, made smaller: scripts are ordinary files, fixed things are no longer settings, and each backup list is a plain list.

## What you edit

```
config/                              yours, private, its own git repository
├─ inventory.yml                     the hosts and how to reach them
├─ group_vars/all/vars.yml           what every host shares: time zone, SSH keys, Cloudflare zones, alert destinations
├─ group_vars/all/vault.yml          secrets every host shares; vault_users, the people and programs that sign in
├─ host_vars/pi/vars.yml             one host: stacks, private_domain, drives, app_users, Copyparty's folders, backups, host parts
├─ host_vars/pi/vault.yml            one host's secrets; vault_myapp_password is ${MYAPP_PASSWORD} in myapp's compose.yml
└─ stacks/
   ├─ myapp/compose.yml              an app of yours: an ordinary Compose file, no Jinja
   ├─ gitea/compose.override.yml     optional: your change to a shipped app on every host, kept out of this repo
   └─ ntfy/compose.pi.yml            optional: a change to an app on the host pi alone
ansible/stacks/<app>/compose.yml     a shipped app: the plain place to change its port, version, limit or options
```

Each stack's `.env` is written by the deploy, the same way for all: six values about the host (`TZ`, `HOST`, `ADDRESS`, `DOMAIN`, `FAST`, `PRIMARY`), then the secrets of that stack its Compose files name. You never edit one. The table of names: [docs/apps.md](./docs/apps.md#what-a-compose-file-can-use).

## The nine jobs

The host is `pi`, the private domain `pi.example.com`, the people `you` and `friend`. The file changes of jobs 1 to 6 were made on a copy of `config.example`, run through the deploy's own checks, and the result read back with `docker compose config`. The commands that reach a host were not run.

### 1. Add an app from its upstream Compose file

New file `config/stacks/uptime-kuma/compose.yml`: the upstream example with one line changed, the volume (`./data` became `${FAST}/appdata/uptime-kuma`), and `container_name` for `just tunnel` and `docker logs`.

```yaml
services:
  uptime-kuma:
    image: louislam/uptime-kuma:2
    container_name: uptime-kuma
    restart: unless-stopped
    volumes:
      - ${FAST}/appdata/uptime-kuma:/app/data
    ports:
      - "3001:3001"
```

In `config/host_vars/pi/vars.yml`, one name added:

```yaml
stacks: [caddy, tinyauth, ntfy, dozzle, uptime-kuma, homepage]
```

```bash
just check-config                    # the deploy's own checks, on the laptop alone
just deploy uptime-kuma --limit pi   # opens at http://pi:3001
```

Left as `./data`, the deploy stops before it changes anything and prints the line to write. The local backup covers the folder once `backup_local_enabled` is on, as part of the drive. Uptime Kuma's SQLite database is then copied while it runs; a [`dump.sh`](./docs/extending.md#dump-a-database) is yours to write.

### 2. Put it behind the login, for you and friend, and close its port

`config/stacks/uptime-kuma/compose.yml`: `ports:` goes, `labels:` and `networks:` come.

```yaml
services:
  uptime-kuma:
    image: louislam/uptime-kuma:2
    container_name: uptime-kuma
    restart: unless-stopped
    volumes:
      - ${FAST}/appdata/uptime-kuma:/app/data
    labels:
      caddy: uptime-kuma.${DOMAIN}
      caddy.import: tinyauth_forwarder
      caddy.reverse_proxy: uptime-kuma:3001

networks:
  default:
    name: login-${COMPOSE_PROJECT_NAME}
    external: true
```

`config/host_vars/pi/vars.yml`:

```yaml
app_users:
  "*": [you]
  uptime-kuma: [friend]
```

If friend has no login yet, `just edit vault --all` and, under `vault_users`:

```yaml
  friend:
    password: "a long random password"
    tinyauth_login: true
```

```bash
just deploy caddy,tinyauth,uptime-kuma --limit pi
```

With `ports:` left in, the deploy stops. A port that is meant to be open, such as ssh, is allowed with `x-open-ports: [2222]` beside it.

### 3. Move Gitea's web page from port 3000 to 3300

`ansible/stacks/gitea/compose.yml`, one line under `ports:`:

```yaml
      - "3300:3000"   # the web page
```

```bash
just deploy gitea --limit pi
```

The edit reaches every host that runs Gitea. For this host only, the change goes in `config/stacks/gitea/compose.pi.yml` instead, where `ports: !override ["2222:22", "3300:3000"]` replaces the list.

### 4. Update Immich

`ansible/stacks/immich/compose.yml`, the same version on two lines:

```yaml
    image: ghcr.io/immich-app/immich-server:v3.2.0
    image: ghcr.io/immich-app/immich-machine-learning:v3.2.0
```

`v3.2.0` stands for the newer release; read its notes first.

```bash
ssh <user>@pi sudo systemctl start backup-local   # before a major version: dumps the database and backs up
just deploy immich --limit pi
```

### 5. Set an option the repo never heard of

`ansible/stacks/dozzle/compose.yml`, one line under `environment:`, for every host that runs Dozzle:

```yaml
      DOZZLE_LEVEL: debug
```

```bash
just deploy dozzle --limit pi
```

### 6. Let friend open Dozzle and nothing else

`config/host_vars/pi/vars.yml` (friend's login as in job 2):

```yaml
app_users:
  "*": [you]
  dozzle: [friend]
```

```bash
just deploy tinyauth --limit pi
```

### 7. Try a change on the server, then keep it

```bash
ssh <user>@pi
cd /opt/stacks/dozzle
nano compose.yml          # the same file as in the repo
docker compose up -d
```

To keep it, from the repo root on the laptop:

```bash
scp <user>@pi:/opt/stacks/dozzle/compose.yml ansible/stacks/dozzle/compose.yml   # an app of yours: config/stacks/<app>/ in its place
git diff                                                                         # your change and nothing else
just preview dozzle --limit pi                                                   # shows no change to compose.yml
```

Not kept, the next deploy of that app undoes it.

### 8. Caddy or Tinyauth is down: open Dozzle anyway

No file. On the laptop:

```bash
just tunnel pi dozzle 8080   # then http://localhost:8080; Ctrl-C closes it
```

It works for any running app, by its container's name and the port in its `caddy.reverse_proxy` label. Homepage refuses the address; Crafty needs `https://localhost:8443`.

### 9. Stop managing an app and run it by hand

For Dozzle, which is behind the login, two lines change first in `/opt/stacks/dozzle/compose.yml` on the host:

```yaml
    labels:
      tinyauth.apps.dozzle.users.allow: you   # add: who may open it
networks:
  default:
    name: tinyauth-apps                       # was login-${COMPOSE_PROJECT_NAME}
```

```bash
cd /opt/stacks/dozzle && docker compose up -d
rm .deployed-by-ansible   # a deploy removes only folders that hold this file
```

An app with its own login, such as Gitea, needs only the `rm`. On the laptop, take the app out of `stacks` in `config/host_vars/pi/vars.yml`:

```bash
just deploy '' --limit pi
```

The folder, `.env`, containers and web name stay as they are, and `docker compose` in the folder is yours. The dump before each backup stops, and the backup then copies the live files. "Sign in with Tinyauth" ends for Gitea and Immich, whose own passwords still work, unless you name the app as a client in `tinyauth_config` ([the form](./docs/apps.md#choose-how-people-sign-in)). [Handing it back](./docs/deploy.md#run-an-app-by-hand) starts with copying its `compose.yml` into the repo.

## What differs in the apps

- **36 of the stacks' 62 settings.** Ports, data folders, memory limits, web names, base URLs. `just settings` no longer lists them; you find them by opening the app's `compose.yml`. Changing one in this repo makes a git change that a later upstream merge can conflict with; `compose.override.yml` avoids that.
- **Every `.env.j2`, `backup-exclude.j2` and `oidc-client.yml.j2`** (71 Jinja templates in the repo, now 25 with the host half's). An app of yours that signs in through Tinyauth's OpenID Connect is now named by hand in `tinyauth_config`.
- **Several private domains on one host.** There is one, `private_domain`. A second takes a `caddy_sites` entry or another name in the `caddy:` label.
- **`${...:?}` and the `_DIR` rule** for backups. The deploy reads the real mounts instead, so a folder you forget to declare is still seen, a whole drive without a role included.
- **`env_file: .env` in an app of yours.** The `.env` holds only the names the Compose files use, so a token only the deploy needs stays on the laptop. The deploy stops for such a line and says to write the variables under `environment:`.
- **The restart tasks of Tinyauth, ntfy, Garage, cloudflared and the backups page.** A `files-checksum` label makes Compose recreate the container when a file beside `compose.yml` changed, also after a deploy that stopped halfway. Copyparty and Homepage, whose config is elsewhere, keep a restart task.
- **Dozzle's per-user settings.** It ran in a mode that took the user from Tinyauth and refused everyone without one, so it could not be opened past Caddy. It runs with no login of its own now; settings saved in it are shared and start fresh.
- **Moving the data of every app with one setting** (`fast_appdata_dir`). The folder is always `appdata` on the drive; moving one app is a line in its Compose file.
- **The check for a misspelt app in `app_users`.** An unknown name is taken as an app you run by hand. It opens nothing to anyone extra, but nothing says so.
- **Gitea's runner inside Gitea's stack.** It is a stack of its own, `gitea-runner`.

Added: `just check-config`, which runs the deploy's laptop-side checks on `config/` without a host, `just facts <app>`, which prints what the deploy read from an app's Compose files, and two stops: an open port on an app behind the login and, with a backup on, a Postgres, MySQL or MariaDB image with no `dump.sh`.

Two more things are new: every deploy and preview needs the Docker command line with Compose on the laptop (no engine running), and Tinyauth's read-only Docker proxy container now runs on every host with Tinyauth, not only with Dockge.

## What differs on the host

| Part | For you | Risk |
|---|---|---|
| Scripts | `unlock.sh`, `alert.sh`, `disk-check.sh` and five more are ordinary bash files you can read, run and edit in `ansible/roles/*/files/`. They read a host's own values from small files beside them in `/opt/stacks/scripts`: `encrypted-folders`, `drive-mounts`, `alert.conf`. How full a drive may get, and the watchdog's numbers, are at the top of their script | **Medium.** Unlocking is what every encrypted app waits for |
| Paths | `/opt/stacks` and `/opt/stacks/scripts` are fixed, as the docs already assumed. If you moved `stacks_dir` or `scripts_dir`, this version does not fit your hosts | None otherwise |
| Docker | `docker_options` is `/etc/docker/daemon.json`, word for word. Any Docker option works without a new setting | Low. Moving Docker's storage takes one more line by hand, for containerd |
| Tailscale | Installed by Tailscale's own command. One third-party collection fewer | None on a host that has Tailscale (skipped). Not tried on a new host |
| Raspberry Pi | `pi_enabled` stays `auto` by default; anything but `false` applies the tweaks, on a Raspberry Pi image alone. The role is one file | Low: it edits the boot line. The preview must show no change. A Pi whose image has no `/boot/firmware/cmdline.txt` is skipped without a message |
| ext4 reserve | `reserved_percent` is gone; one `tune2fs` command in [drives.md](docs/drives.md#set-an-ext4-drives-reserved-space) sets it once per drive | None: the drives keep what they have |
| Ghostty | It installs its own terminal entry when you `ssh`, with one line in its config ([host.md](docs/host.md#use-the-terminal-tools)) | None |
| What is backed up | A plain list of paths. What is left out is one list for both backups: `x-not-backed-up` in the Compose files, then `restic_extra_excludes`, in restic's own syntax. The `"- "` and `"- !"` lines are gone | Low. Compare the exclude lists once (step 8) |
| Root-only files | systemd lets the backup job read them, so there is no second restic binary. A backup run by hand with `resticprofile` cannot read them: start the job instead | **Medium.** If the permission does not arrive, every run ends with exit 3. The snapshot is still saved and old ones are kept |
| Database dumps | One script does the checks and the dumps. A failed dump alerts at once, and the backup counts as good | Low |
| Google Drive | Its request limit is one environment line | Low: check one cloud run |
| Late backups | A job that succeeds touches a file in `/var/lib/backup`; `ls -l` there answers "when did it last work". `just backups` also lists this week's alerts. A failure alert quotes the log | **Medium.** A broken check is silent |

And in the tools:

- `ansible-playbook site.yml --tags immich --limit pinas` works as typed in `ansible/`, since `ansible.cfg` names the vault password file. A tag that names nothing stops the play. `just` stays the short form.
- A misspelt setting in `config/` is named before each `just deploy`, `just preview` and `just check-config` (a warning, it does not stop), and fails `just check`.
- The image platform checker is gone. An image with no build for your Pi stops the deploy at the pull, before the old container is replaced.
- `just settings <word>` prints plain text and needs only Python.
- One backup coverage test replaces the drive layouts, so fewer layouts are rendered in tests.

The hook that runs a skipped backup after an unlock stays on purpose: without it an encrypted host could go another day unsaved.

All features stay: single sign-on, encryption, backups with database dumps, bit rot repair, alerts, the direct link, the tunnel.

## Jinja and Ansible you still meet

- **Adding or changing an app:** none. Compose YAML, one `vars.yml` line, `just deploy`.
- **`vars.yml` and the vault:** YAML. `"{{ vault_... }}"` appears in three places only: a provider login or an OpenID client in `tinyauth_config`, an alert destination's token, and a Copyparty remote's password.
- **The error text of a failed deploy** is Ansible's, with the check's own sentence at the top.
- **An app that needs a step Compose cannot do** (an API call after the start, a folder with a given owner): `before.yml` and `setup.yml`, Ansible tasks. Eleven shipped stacks have one. A `check.yml` holds the asserts on a stack's settings; nine have one.
- **How the lists become files:** eleven templates in `ansible/stacks/` (Caddy 2, Copyparty 3, Homepage 2, the backups page 2, Tinyauth 1, ntfy 1). You open them only to change how the repo itself works. `compose.lists.yml` on the host is the readable result for caddy, copyparty and backups.
- **New Python to maintain:** `ansible/filter_plugins/compose.py`, which runs `docker compose config` and reads the result, and `env.py`, which makes the `.env` values. [docs/how-it-works.md](./docs/how-it-works.md) explains both to someone new to Ansible.
- **The host roles** (drives, backups, encryption, Tailscale) are Ansible, switched in `vars.yml`. Their templates are only for files made mostly of settings, such as the backup's.

## Settings to change in `config/`

Remove or rename these. `just check` fails with the name of each one left, except two you search for: `reserved_percent`, a key inside `drives`, and `docker_network`, which is also the name of an Ansible module. A deploy only warns and goes on without the setting, so **do not deploy until `just check` passes**.

| Today, for the apps | Here |
|---|---|
| `caddy_private_domains: [a]` | `private_domain: a` |
| `ntfy_data_dir`, `caddy_data_dir`, `tinyauth_data_dir`, `immich_photos_dir`, any other `*_dir` of an app | that mount in `config/stacks/<app>/compose.<host>.yml` ([the form](./docs/encryption.md#keep-an-app-up-while-locked)) |
| `*_port`, `*_memory_limit` | `ports:`, `mem_limit:` in the app's `compose.yml` or `compose.<host>.yml` |
| `tinyauth_url` | the `caddy` label in `config/stacks/tinyauth/compose.<host>.yml` ([the form](./docs/login.md#put-the-login-in-front-of-a-public-name)) |
| `tinyauth_environment`, `tinyauth_session_expiry` | `tinyauth_config`, in the shape of Tinyauth's file |
| `gitea_root_url`, `gitea_ssh_domain`, `gitea_subdomain`, `ntfy_base_url`, `homepage_host`, `immich_subdomain` | the lines of the same meaning in the app's Compose file |
| `ntfy_ios_push_enabled: false` | `NTFY_UPSTREAM_BASE_URL: ""` in `config/stacks/ntfy/compose.override.yml`, or the line taken out |
| `immich_job_concurrency: {smartSearch: 1}` | `immich_settings: {job: {smartSearch: {concurrency: 1}}}` |
| `immich_transcode_policy`, `immich_accepted_video_codecs` | `immich_settings: {ffmpeg: {transcode: ..., acceptedVideoCodecs: [...]}}` |
| `caddy_dns_api_token` naming another vault entry | that entry renamed to `vault_caddy_dns_api_token` in the host's vault |
| `crafty_mc_ports` | `ports:` and `x-open-ports` in Crafty's Compose file |
| `scrutiny_collect_schedule` | `COLLECTOR_CRON_SCHEDULE` in Scrutiny's Compose file |
| `homepage_links` | nothing: Homepage has no group of your own links |
| `garage_cors_allowed_origins` | edit `ansible/stacks/garage/cors/Caddyfile`, which allows every origin |
| a runner token in the vault | `gitea-runner` after `gitea` in `stacks` |

| Today, for the host | Here |
|---|---|
| `docker_log_opts`, `docker_data_root` | `docker_options`, all its lines ([drives.md](docs/drives.md#move-dockers-storage)) |
| `restic_local_rules`, `restic_cloud_rules` and their `_extra_` forms | `restic_*_paths`, `restic_*_extra_paths` for paths, `restic_extra_excludes` for the rest, without the `"- "` |
| `"{{ immich_photos_dir }}"` in a backup list | the folder itself, such as `/mnt/primary/appdata/immich/photos` |
| `drive_full_percent`, `connectivity_watchdog_*` other than `_enabled` | the top of the script |
| `reserved_percent` on a drive | nothing: the drive remembers it |
| `docker_network`, `pi_cmdline_file`, `journal_storage`, `zram_writeback_enabled`, `stacks_dir`, `scripts_dir`, `stack_dump_scripts_dir`, `encryption_hooks_dir` | nothing: fixed |
| `restic_command_timeout`, `restic_cloud_rclone_args`, `backup_read_all_files_enabled`, `backup_logs_dir`, `backup_status_file` | nothing |

`pi_enabled: auto` stays valid.

## Move the two running hosts, in this order

**Where this stands:** both hosts run this version, and steps 1 to 12 are done on both, except step 11 (lock and unlock). Left: step 11, step 13, and the merge in step 14. Until the merge, deploy from this folder: a deploy from the main folder puts the old version back.

Container names, image versions, data folders and networks are the same as today. Comparing what Compose makes of every stack before and after, on the test host, only these differ: Tinyauth, ntfy, Gitea and Dozzle (environment or mounts), a `files-checksum` label on five stacks, the runner's project, names under a second private domain, and one environment line of the backups page. Every app with a Homepage tile also loses its `homepage.group` label, so its first deploy recreates its container: a short stop, with no change to its data. That includes Crafty, so choose a moment when nobody is playing.

### On the laptop, once

1. Install the Docker command line ([docs/setup.md](./docs/setup.md#1-install-the-tools-on-the-laptop)); `docker compose version` must answer.
2. Work in this version's own folder, so today's setup stays usable. From the main repo's root:

   ```bash
   cp -R config scratch/versions/b-direct/config   # a full copy, its git history and .vault-pass too
   cd scratch/versions/b-direct && just deps
   git -C config switch -c version-b
   ```

3. Change the settings in the tables above.
4. Convert each stack of your own: write the `.env.j2` values into its `compose.yml`, keep secrets as `${<STACK>_<WHAT>}`, take `env_file: .env` out and write its variables under `environment:`, turn `backup-exclude.j2` into `x-not-backed-up`, an `oidc-client.yml.j2` into `tinyauth_config.oidc.clients`, and delete the three files. Give one that runs a database a `dump.sh`, and one behind the login that keeps a port open on purpose an `x-open-ports`. The deploy stops while a `.env.j2` is there. Its lines in `vars.yml` go too.
5. Run `just check` and `just check-config` until both pass.

### On each host

One host at a time, the less important one first, and best the one without encrypted folders. Do it when no backup is running, and be there: do not start in the evening before a night backup. On a host with encrypted folders, unlock them first. `pinas` stands for the host.

6. Before the first deploy, from the **main** folder: every backup job must say `ok`. Do not go on with a late or failed backup.

   ```bash
   just backups pinas
   ```

   Then on the host, take a fresh backup, note which containers run, since some may be stopped on purpose, and keep the old exclude lists to compare:

   ```bash
   sudo systemctl start backup-local
   docker ps -a
   mkdir -p ~/old && cp /opt/stacks/scripts/restic-excludes-*.txt ~/old/
   ```

7. From here on in this version's folder, read the preview:

   ```bash
   just preview '' --limit pinas
   ```

   - **Every line under `volumes:` in a `compose.yml` must name the folder in use today.** On the host, `docker inspect -f '{{range .Mounts}}{{.Source}} -> {{.Destination}}{{println}}{{end}}' <container>` prints it.
   - Expect no change to `/etc/docker/daemon.json`, `/boot/firmware/cmdline.txt`, the journald drop-in or fstab. A changed `daemon.json` restarts Docker.

8. Tell the new check when the backups last ran, or it alerts "never" the next morning. Only because step 6 said `ok`. On the host, as the Ansible user, and only the jobs this host has:

   ```bash
   sudo install -d -o "$USER" -g "$USER" /var/lib/backup                 # -d: a folder; -o, -g: its owner
   touch /var/lib/backup/backup-local /var/lib/backup/backup-check       # and backup-cloud
   ```

   Deploy the host half. All of it in one go, because any deploy of this version, also of one app, writes the new backup scripts, and they need the new backup jobs. The apps keep running as they are.

   ```bash
   just deploy storage,base,pi,zram,tailscale,encryption,connectivity_watchdog,backup --limit pinas
   ```

   Compare the exclude lists on the host. `<` is a line only the old lists had, `>` one only the new list has.

   ```bash
   diff <(grep -hv '^#' ~/old/*.txt | sort -u) <(grep -v '^#' /opt/stacks/scripts/restic-excludes.txt | sort -u)
   ```

   Expect these, for the apps this host runs, and nothing else. Stop at any other line:

   - `<` a `/.cache` line for each data drive (`/mnt/data/**/.cache`); `**/.cache` covers them all, and shows as `>` if this host had no cloud list
   - `<` `/opt/stacks/scripts/alert.sh` and `>` `/opt/stacks/scripts/alert.conf`: the tokens moved
   - `<` Copyparty's `remotes` folder, and with `copyparty_remotes` set `>` `remotes/cache` and `remotes/mounts` in it
   - `<` Copyparty's `config/copyparty`, if `backup_read_all_files_enabled` was `false`: it is backed up here
   - `<` `/run/unlock-page`: not a data folder
   - `>` `/opt/stacks/homepage/config`, which every deploy writes, and folders under Docker's `volumes/` (Immich's models, the backups page's cache)
   - `<` an empty line, and any line of your own you changed or dropped in steps 3 and 4

9. Send a test alert and run a backup. It must end without exit 3.

   ```bash
   /opt/stacks/scripts/alert.sh system test "test alert" "hello"
   sudo systemctl start backup-local; systemctl show -P Result backup-local   # prints success
   journalctl -u backup-local -n 50                                           # the dumps ran, and no "permission denied"
   ```

   If it ends with exit 3 and `permission denied`, the permission did not reach restic. The old binary still has it: add these lines above `base:` in `ansible/roles/backup/templates/profiles.yaml.j2`, run `just deploy backup --limit pinas`, and keep `/usr/local/bin/restic-backup` in step 13.

   ```yaml
   global:
     restic-binary: /usr/local/bin/restic-backup
   ```

10. Force one failure and check that the alert names the reason. `backup-check` is safe to fail: it only reads.

    ```bash
    sudo mv ~/.restic-password ~/.restic-password.off
    sudo systemctl start backup-check                    # fails: no password file
    sudo mv ~/.restic-password.off ~/.restic-password
    sudo systemctl reset-failed backup-check             # clear the failed state
    ```

11. On the host with encrypted folders: one lock, then one unlock, from a terminal and from the unlock page.

    ```bash
    just lock pinas && just encryption-status pinas && just unlock pinas
    ```

    If `unlock.sh` itself does not work, this mounts one folder by hand, on the host:

    ```bash
    sudo gocryptfs -allow_other /mnt/data/.photos.gocryptfs /mnt/data/photos   # -allow_other: containers may read it
    ```

12. Deploy the apps in parts, and look after each. Leave out what the host does not run. The last command starts every stack in `stacks`, also ones stopped on purpose: stop those again.

    ```bash
    just deploy ntfy --limit pinas                          # then the test alert of step 9 again
    just deploy caddy,tinyauth --limit pinas                # then sign in, and open one app
    just deploy gitea,gitea-runner --limit pinas            # the runner's container moves to its own project
    just deploy '' --limit pinas
    ```

    Then run `backup-local` once more as in step 9: the dumps now come from the new containers.

13. After a day with a good backup, and one good `backup-cloud` too (start it by hand, or wait for Sunday), delete what nothing uses:

    ```bash
    cd /opt/stacks/scripts && rm -f backup-stacks.sh backup-after.sh backup-stale.py restic-excludes-local.txt restic-excludes-cloud.txt
    sudo rm -f /usr/local/bin/restic-backup /etc/terminfo/x/xterm-ghostty /usr/local/share/xterm-ghostty.terminfo
    rm -rf ~/old /mnt/backup/logs /mnt/backup/stack-dumps/.failed-dumps   # a cloud-only host: /var/lib/backup-work/...
    ```

14. Do the other host, from step 6. Then merge the branch, and the `version-b` branch of `config/`. Last, delete `diff: false` and its comment from "Install the alert script" in `ansible/roles/base/tasks/alerts.yml`: it only keeps the tokens in the old `alert.sh` out of the first preview.

**Going back:** `just deploy '' --limit <host>` from the main folder, whose `config/` was never changed. It writes today's files over these and removes the `gitea-runner` stack; no data format changes. Run `backup-local` once after it: the old stale check reads a status file this version does not write.

**Risks**

- A data folder left out of the settings makes its app start empty on the default folder. The deploy stops for a misnamed `compose.<host>.yml`, but not for a missing one. The old data is untouched, but Immich or ntfy would write in the wrong place until noticed. Steps 3 and 7 are the guard.
- Tinyauth starts from a new kind of config. If it fails, every name behind the login is closed until it is fixed; `just tunnel`, host ports and SSH still work. Keep an SSH session open.

## Checked on the two hosts

- Every container came back with the same data folders, and every web name answers as before. A wrong password is refused, and the right one opens the apps behind the login.
- The backup job reads root-only files, the database dumps come from the new containers, and `backup-check` failed on purpose sends an alert that names the reason.
- ntfy takes alerts from both hosts and refuses anyone without an account.
- Gitea's runner came back under its old registration, in its own stack.

## Not checked yet

- Locking and unlocking with the new `unlock.sh`, from a terminal and from the unlock page. The page reaches the host and shows the folders' state.
- A restart of either host.
- Setting up or removing an encrypted folder on a host (tested in containers, on ext4 and btrfs).
- Restoring from a backup made by this version. The dumps and the restic repository keep their format.
- `just tunnel`, Tailscale's install on a new host, and folders Docker creates on a new host, which root then owns.
- Going back to the old version after this one was deployed.
