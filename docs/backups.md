# Backups

Backups use [restic](https://restic.readthedocs.io/), run by [resticprofile](https://creativeprojects.github.io/resticprofile/) from systemd timers. The settings are in `ansible/roles/backup/defaults/main.yml`, the jobs in `vars/main.yml`, the restic options in `templates/profiles.yaml.j2`.

**Something went wrong?**

| Situation | Go to |
|---|---|
| Lost or removed files | [Restore: files](#restore-files) |
| Immich, Gitea or Garage data is broken | [Immich](#restore-immich-database), [Gitea](#restore-gitea), [Garage](#restore-garage) |
| All drives gone | [Disaster recovery](#disaster-recovery-all-drives-fail) |
| A backup failed or did not run | [Checking backup status](#checking-backup-status) |
| The backup drive dropped out | [troubleshooting.md](./troubleshooting.md#the-backup-drive-disconnected) |
| Lost the restic password | Nothing opens a repository without `vault_restic_password`. Start a new repository and keep the password in a password manager |

Paths below use `/mnt/backup` for the backup drive and `/mnt/fast`, `/mnt/primary` for the data drives: use your own mounts from `drives`.

## Switching backups on

Set either or both in `config/host_vars/<host>/vars.yml`, then `just deploy '' --limit <host>`:

```yaml
backup_local_enabled: true    # daily to the drive with the `backup` role, plus a weekly check
backup_cloud_enabled: true    # weekly offsite to restic_cloud_repository
restic_cloud_repository: "rclone:gdrive:/pinas-backups"   # needed with backup_cloud_enabled
```

- Every repository's password is `vault_restic_password` in `config/group_vars/all/vault.yml` (`just edit vault`); `just setup` puts a random one there. Keep a copy in your password manager: no backup holds it.
- The local backup needs a `drives` entry with the `backup` role and a `uuid` ([drives.md](./drives.md)). The deploy stops without one, or when the drive is not mounted.
- Give each host its own cloud path: a prune locks the repository against other hosts.
- Set `system_alert_to` to a name from `ntfy_destinations` to get a phone alert when a job fails. With the default `""` a failure only reaches the journal.

Switching both off and deploying removes the timers, scripts and profiles. The repositories, dumps, logs and password file stay.

<details>
<summary>Changing the password, and a cloud-only host</summary>

- Changing `vault_restic_password` does not change an existing repository: it still opens only with the password it was made with, so every backup fails. The deploy keeps the replaced file beside the new one (`~/.restic-password.<number>.<date>~`): copy it back over `~/.restic-password` to undo.
- A cloud-only host keeps its logs and dumps in `/var/lib/backup-work` on the root drive and has no automatic integrity check ([check by hand](#cloud-repository-restic)).

</details>

## First backup

The first run reads and hashes everything: hours for hundreds of GB over USB. Start it by hand right after the deploy:

```bash
sudo systemctl start --no-block backup-local   # run the daily job now; --no-block returns at once, and it keeps going after you log out
journalctl -u backup-local -f                  # follow its output; Ctrl-C stops following, not the backup
```

The 02:00 timer does not start a second copy while it runs. Afterwards `just backups <host>` shows `ok`.

## What runs automatically

| Job | When | What it does |
|---|---|---|
| `backup-local` | Daily 02:00 | Mount and free-space checks, the database dumps, a backup to the local repository, then forget and prune |
| `backup-check` | Saturday 05:00 | `restic check` on the local repository, reading a 5% sample of the data |
| `backup-cloud` | Sunday 04:00 | The checks and dumps, a backup of each cloud path, then forget and prune |
| `backup-stale` | Daily 09:00 | Alerts when the local backup has not run for 30 hours, or a cloud one for 8 days |

- Times are in the host's `timezone`. A run missed while the host was off is not made up: `backup-stale` reports it.
- A failed job alerts; its log is in `journalctl -u <job>`.
- Kept snapshots: `restic_local_keep` (default 7 daily, 4 weekly, 1 monthly) and `restic_cloud_keep` (12 weekly, 6 monthly). Forget and prune run only after a backup that succeeded.
- `backup-before.sh` stops a backup when a drive is not mounted or an encrypted folder is locked, so restic never saves an empty folder, and the local one when the backup drive is 95% full (prune needs room).
- Each job's last result goes to `/mnt/backup/logs/status.json` and the dumps to `/mnt/backup/service-dumps` (`backup_logs_dir`, `service_dumps_dir`); the logs are in the journal.

<details>
<summary>Changing times, the timeout, locks</summary>

- **Times** are the `when` fields of `backup_jobs` in `roles/backup/vars/main.yml`, in systemd's calendar format (`systemd-analyze calendar "Sat 05:00"` shows the next runs). Edit one and deploy. Keep the check away from the backup.
- **Timeout:** a job running longer than `restic_command_timeout` (default 23 hours, enough for a first backup over USB 2) is stopped and alerts, so a stalled drive or network cannot hold the repository lock.
- **Locks:** resticprofile removes a stale lock left by a restic killed mid-run. The restic cache (`restic_cache_dir`) is safe to delete.

</details>

## What is backed up where

| Data | Local (daily) | Cloud (Sunday) |
|---|---|---|
| The `primary` and `fast` drives (photos, Copyparty files, every stack's data) | Yes | Only paths you add to `restic_cloud_extra_rules` |
| Copyparty's config (`copyparty_config_dir`) | Yes | Yes |
| `/opt/services` (rendered compose and `.env` files, scripts) | No | Yes |
| Database dumps (`service_dumps_dir`) | Yes | Yes |
| Immich database | Dump only | Dump only |
| Gitea | Dump, plus its data folder | Dump only |
| Garage | Metadata as a dump; data blocks as plain files | Metadata dump only |
| Restic password, rclone login, alert tokens, Cloudflare token | No | No |

A host with no `fast` or `primary` drive backs up the ansible user's home instead. With the cloud backup on, each deploy prints the stack data it leaves out.

- **Checked (local):** the deploy fails when a stack's data folder (each `*_DIR=` line of its `.env.j2`) or an encrypted folder lies outside every local path, so moving data to a drive without a role cannot silently drop it. To leave a folder out on purpose, add `"- /that/folder"` to `restic_local_extra_rules`.
- **Dumps:** a stack with a live database has a `dump.sh`. The stacks role installs it as `/opt/services/scripts/dump.d/<stack>.sh`; before each backup `backup-services.sh` runs every script there, passing the dump folder as `$1`, and keeps the last 3 files named `<stack>-*`. Your own stack gets one from `config/stacks/<name>/dump.sh` (copy `ansible/stacks/gitea/dump.sh`).

<details>
<summary>Always excluded, and why</summary>

- Caches: `**/.cache`, `restic_cache_dir`, and the local repository itself.
- Logins (the restic password, rclone config, Cloudflare token, alert tokens and `alert.sh`): a deploy writes them again from the vault.
- The encrypted copy of each encrypted folder, except its `gocryptfs.conf` ([encryption.md](./encryption.md)), and Docker's storage when `docker_data_root` is set.
- From the stacks: live databases carried as dumps (Immich, Garage), and what is rebuilt after a restore (Gitea's SSH host keys, Caddy's certificates, Tinyauth's OIDC keys, Copyparty's `hist`, salts and certificate, Scrutiny's history, Crafty's backup archives).

The lists are `roles/backup/templates/restic-excludes-*.txt.j2` and each stack's `backup-exclude.j2`.

</details>

### Root-only files

The backup runs as the ansible user, but some files (a container's secrets, for example) only root can read. With `backup_read_all_files: true` (the default) it runs its own copy of restic, `/usr/local/bin/restic-backup`, with the Linux capability `cap_dac_read_search` ("read any file"). The cost: whoever runs commands as the ansible user can read any file on the host through that copy, without sudo. Each deploy copies restic again, so an apt upgrade is picked up.

With `backup_read_all_files: false` the packaged restic runs, and each root-only file makes a run exit 3: the snapshot is saved, nothing is pruned, and the job alerts. Exclude the file or change its permissions. Every drive's `lost+found` is one.

A restore runs as the ansible user and cannot write into root-owned folders: for those run `sudo resticprofile -c /opt/services/scripts/profiles.yaml local.restore ... --no-cache` (an alias does not work after `sudo`; `--no-cache` keeps root out of the backup user's restic cache, and a deploy gives back any cache root wrote to).

## Choosing what is backed up

Two lists decide it, one rule per line: `restic_local_rules` and `restic_cloud_rules`. Add to the defaults with `restic_local_extra_rules` and `restic_cloud_extra_rules`; setting a main list replaces its default (the drives drop out unless you list them).

```yaml
restic_local_extra_rules:
  - /home/pi/notes                          # a path: back it up
  - "- **/*.iso"                            # "- " and a pattern: leave it out
  - "- !/mnt/primary/downloads/keep.iso"    # "- !": put back what an earlier line left out
restic_cloud_extra_rules:
  - "{{ immich_photos_dir }}"               # upload Immich's photos too
```

Quote the `- ` lines in YAML. The deploy fails if a line is none of the three forms.

<details>
<summary>Rule details and snapshot groups</summary>

- Your `- ` lines come after the built-in excludes, so `- !` can undo a default. The syntax is [restic's](https://restic.readthedocs.io/en/stable/040_backup.html), not gitignore's: `- !` cannot bring back a file inside a folder left out whole.
- In the cloud each path is its own profile and snapshot group (`cloud-1` is the dumps, then one per path), and a `- ` line applies to all of them.
- restic groups snapshots by host and paths. Adding or removing a path line starts a new group; the old one stops growing but keeps its snapshots until you remove them: `snapshots --group-by host,paths`, then `forget <snapshot-id> --prune` ([how](#running-restic-by-hand)). A `- ` line never splits a group, so tune with those first.

</details>

## Running restic by hand

SSH in as the ansible user (not root) and set this once per session. resticprofile then fills in the repository, password and cache, and for the cloud the rclone options:

```bash
alias rp='resticprofile -c /opt/services/scripts/profiles.yaml'
```

`rp local.<command>` runs a restic command on the local repository, `rp cloud-1.<command>` on the cloud one; anything after it goes to restic. To run a whole job now, with its alert: `sudo systemctl start backup-cloud` (or another job name).

## Inspecting a snapshot

```bash
rp local.snapshots                            # every snapshot and its ID
rp local.ls latest /mnt/primary/shared        # the files under a path in the newest snapshot
rp local.find '*.pdf'                         # which snapshots hold a matching file
rp local.diff <old-id> <new-id>               # what changed between two snapshots
```

`latest` works in place of an ID. More in restic's [working with repositories](https://restic.readthedocs.io/en/stable/045_working_with_repos.html). The [backup viewer](#backup-viewer) does the same in a browser.

## Restore: files

`rp` is the alias from [running restic by hand](#running-restic-by-hand); for root-owned folders such as Immich's photos, [use sudo](#root-only-files). `--target` needs real free space: `/tmp` can be a RAM disk and the root drive small, so use a path on a data drive. With encrypted folders, run `just unlock <host>` first: a locked folder refuses writes.

```bash
# Into a scratch folder, to look first (originals untouched)
rp local.restore latest --include /mnt/primary/shared/files --target /mnt/primary/restore-scratch

# Back to the original paths (replaces the current files)
rp local.restore latest --include /mnt/primary/shared/files --target /
```

A file deleted before the last backup is not in `latest`: `rp local.find '<name>'` lists the snapshots that hold it; use one of their IDs. `latest` is the newest snapshot of any group: with several groups, take the ID from `rp local.snapshots`. To copy files to another machine instead, download them from the [backup viewer](#backup-viewer).

## Restore: Immich database

```bash
ls -lh /mnt/backup/service-dumps/immich-db-*.sql.gz        # pick a dump
docker stop immich_server
/opt/services/scripts/restore-services.sh immich /mnt/backup/service-dumps/immich-db-<timestamp>.sql.gz
docker start immich_server
```

The dump holds only the `immich` database and replays into the one Postgres creates on first start, so it also works on a fresh container after a disk loss.

## Restore: Gitea

```bash
ls -lh /mnt/backup/service-dumps/gitea-dump-*.zip
/opt/services/scripts/restore-services.sh gitea /mnt/backup/service-dumps/gitea-dump-<timestamp>.zip   # stops and starts Gitea itself
```

The restore **replaces** Gitea's data and repositories with the dump's: whatever was pushed since is gone, so copy it first. If the restore fails, Gitea stays stopped.

## Restore: Garage

Garage's metadata (`garage_meta_dir`) is backed up only as the `garage-meta-*.tar.gz` dump, which holds the node key: keep it as private as the vault. The data blocks are plain files. A deploy stops while the blocks folder has files and the metadata folder is empty (Garage would start a new, empty cluster): restore the metadata first.

```bash
docker stop garage
mkdir -p /mnt/fast/garage-restore
tar -xzf /mnt/backup/service-dumps/garage-meta-<timestamp>.tar.gz -C /mnt/fast/garage-restore
META=/mnt/fast/appdata/garage/meta                     # your garage_meta_dir
sudo mv $META/db.lmdb $META/db.lmdb.old                # keep the broken one until the restore checks out
sudo mkdir $META/db.lmdb
# The newest snapshot is one LMDB file: it becomes data.mdb
sudo cp /mnt/fast/garage-restore/snapshots/<newest>/db.lmdb $META/db.lmdb/data.mdb
sudo cp /mnt/fast/garage-restore/{node_key,node_key.pub,cluster_layout} $META/
docker start garage
```

Delete `db.lmdb.old` and the scratch folder once buckets and keys show up in the web UI.

## Disaster recovery (all drives fail)

You need the vault password and a copy of `config/` from a laptop.

1. Reinstall the OS on the root drive.
2. Prepare the new drives and put their `uuid` values in `drives` ([drives.md](./drives.md)).
3. `just deploy '' --limit <host>`. The stacks start empty. Run `just unlock <host>` if you use encrypted folders.
4. Stop the weekly job, so its next run does not make the empty host the newest snapshot: `sudo systemctl stop backup-cloud.timer` (the next deploy starts it again). Each path is its own group, so restore each group's newest snapshot:

   ```bash
   rp cloud-1.snapshots --group-by paths          # one group per path; note each group's newest ID
   rp cloud-1.restore <snapshot-id> --target /    # once per group
   ```

5. Restore the databases from the restored dumps: [Immich](#restore-immich-database), [Gitea](#restore-gitea). [Garage](#restore-garage)'s metadata is useful only with its data blocks, which by default are not in the cloud.
6. `just deploy '' --limit <host>` again, so the rendered files match `config/`.

With the default rules the cloud holds no photos or Copyparty files. Those come back only from an [offline copy](#offline-copy-on-a-second-drive) (`restic -r <copy> restore`).

## Checking backup status

```bash
just backups pinas    # each job's last run and result, then when each runs next
```

On the host:

```bash
journalctl -u backup-local -n 100    # a job's full log (or backup-cloud, backup-check, backup-stale)
rp local.snapshots --tag daily       # the snapshots themselves; the cloud ones have --tag weekly
```

`just backups` reads resticprofile's status file (`backup_status_file`, `/mnt/backup/logs/status.json`).

## Cloud repository (restic)

`restic_cloud_repository` picks the backend by its prefix. The deploy creates the repository if it is new, and only warns when the cloud does not answer.

**Google Drive** (`rclone:gdrive:/<path>`) goes through rclone, which the deploy installs. Its login needs a browser, so the token comes from the vault:

```bash
rclone authorize "drive" --drive-scope drive.file   # on your laptop: sign in, it prints a JSON token
just edit vault                                      # add it as vault_rclone_gdrive_token: '<the JSON>'
just deploy '' --limit pinas                         # writes ~/.config/rclone/rclone.conf on the host
```

The deploy writes `rclone.conf` only when it is missing, because rclone saves refreshed tokens into it. To replace a broken login, delete `~/.config/rclone/rclone.conf` on the host and deploy again.

Nothing checks the cloud repository on a schedule, since a full check reads all of it over the network. Run one now and then:

```bash
rp cloud-1.check --read-data-subset=5%    # the structure, plus a 5% sample of the stored data
```

<details>
<summary>Google quotas and token expiry, and SFTP</summary>

- rclone's default Google client is shared by every rclone user, so a busy run can get `403 RATE_LIMIT_EXCEEDED`. The cloud profiles send fewer requests: 64 MiB packs and `restic_cloud_rclone_args` (`--tpslimit=4`).
- Google expires the token after 7 days for an app in "Testing" status, and after 6 months unused. If cloud backups fail with an auth error, make a new token and replace `rclone.conf` as above.
- Only the remote named `gdrive` exists; the deploy stops on any other rclone remote.
- **SFTP** (`sftp:backup@server:/srv/restic`) uses the ansible user's SSH setup: a key without a passphrase, and the server in `~/.ssh/known_hosts`, or the job waits on a prompt and fails.

</details>

## Backup viewer

Add `backups` to the host's `stacks` for a read-only page at `https://backups.<first caddy_private_domains entry>`: job results, the backup drive's free space, local snapshots, diffs, file search, browsing and downloads. Each file and folder shows the command that restores it on the host, to copy and run over SSH; the page itself changes nothing.

- It needs `backup_local_enabled`, and the `caddy` and `tinyauth` stacks: it has no login of its own.
- Only the users in `backup_viewer_users` get in (default: the first user in `vault_tinyauth_users`). They can download any backed-up file.
- The repository, logs and password file are mounted read-only and every restic call uses `--no-lock`, so it cannot change or lock a backup.

## Offline copy on a second drive

`restic copy` copies snapshots into a second repository, for example on a drive you unplug and keep elsewhere. Create it once, with the first one's chunker settings so the same data is stored once:

```bash
# -r: the new repository; --from-repo: the one to copy from; each needs its own password option
restic -r /mnt/offline/restic-repo init \
  --password-file ~/.restic-password \
  --from-repo /mnt/backup/restic-repo --from-password-file ~/.restic-password \
  --copy-chunker-params
```

Then copy new snapshots whenever the drive is plugged in (restic skips the ones already there):

```bash
restic -r /mnt/offline/restic-repo copy \
  --password-file ~/.restic-password \
  --from-repo /mnt/backup/restic-repo --from-password-file ~/.restic-password
```
