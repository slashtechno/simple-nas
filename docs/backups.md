# Backups

[restic](https://restic.readthedocs.io/) snapshots, run by [resticprofile](https://creativeprojects.github.io/resticprofile/) from systemd timers. Switches: `backup_local_enabled` and `backup_cloud_enabled` (both off). Settings: `just settings restic` and `just settings backup`. Needs: `vault_restic_password`; for the local backup a `backup` drive with a `uuid` ([drives.md](./drives.md)); for the cloud backup `restic_cloud_repository`. Getting data back is [recover.md](./recover.md).

## How it works

```mermaid
flowchart LR
  D["dump.sh of each stack with a database"] --> S["stack dumps"]
  F["fast and primary drives"] -->|"daily 02:00"| L[("local repository on the backup drive")]
  S --> L
  S -->|"Sunday 04:00"| C[("cloud repository")]
  O["/opt/stacks and Copyparty's config"] --> C
  L -->|"the 15th, 05:00"| K["check: reads all of it"]
```

The two backups are not nested. The local one holds the data drives, so it restores a file or a drive. It sits in the same box as the data: theft, fire, a power fault or a bad batch of drives takes both, and only the cloud or an [offline copy](#keep-an-offline-copy) survives that. The cloud one is small by default: the dumps and the rendered files, enough to rebuild the apps but not your photos, until you add paths to it. A live database server is never copied as files; its stack's `dump.sh` writes a dump first and the backup takes that.

Each run makes one snapshot of every path in its list, and only when each data drive is mounted and each [encrypted folder](./encryption.md) unlocked: a snapshot of an empty folder would push good ones out. After a run that succeeded, restic forgets the old snapshots that `restic_local_keep` or `restic_cloud_keep` does not keep, counting all of a host's snapshots together, so a changed path list needs nothing. Each job that succeeds touches its file in `/var/lib/backup`, and `backup-stale` (daily 09:00) alerts when the local backup has had no good run for 30 hours, its check for 5 weeks, or a cloud backup for 8 days. With `system_alert_to` unset nothing is pushed: `just backups <host>` shows each failed and late job.

## Switch backups on

1. Set either or both in `config/host_vars/<host>/vars.yml`. Give each host its own cloud path: a prune locks the repository against other hosts.

   ```yaml
   backup_local_enabled: true
   backup_cloud_enabled: true
   restic_cloud_repository: "rclone:gdrive:/pinas-backups"
   ```

2. For Google Drive, [set up the cloud repository](#set-up-the-cloud-repository) first.
3. Deploy. It creates each repository that is new; when the cloud does not answer it only warns.

   ```bash
   just deploy '' --limit pinas
   ```

4. Start the first backups and the check by hand on the host, or `backup-stale` reports a job that never ran. The local one reads and hashes everything: hours for hundreds of GB over USB. The timer does not start a second copy while one runs.

   ```bash
   sudo systemctl start --no-block backup-local   # --no-block: return at once; the job keeps going after you log out
   sudo systemctl start --no-block backup-cloud   # with backup_cloud_enabled
   sudo systemctl start --no-block backup-check   # waits for the backup, then reads all of it back
   journalctl -u backup-local -f                  # -f: follow its output; Ctrl-C stops following, not the backup
   ```

To get a phone alert when a job fails, set `system_alert_to` ([alerts.md](./alerts.md)). What switching both off removes: [deploy.md](./deploy.md#switch-a-part-off).

## Check backup status

```bash
just backups pinas   # each job's last good run, this week's alerts, then when each runs next
```

On the host (`rp` is the alias from [recover.md](./recover.md#before-you-start)):

```bash
journalctl -u backup-local -n 100    # a job's full log; also backup-cloud, backup-check, backup-stale
rp local.snapshots                   # the snapshots themselves; cloud: rp cloud.snapshots
sudo systemctl start backup-cloud    # run a whole job now, with its alert (skipped while a folder is locked)
```

## Inspect a snapshot

```bash
rp local.snapshots                        # every snapshot and its ID
rp local.ls latest /mnt/primary/shared    # the files under a path in the newest snapshot
rp local.find '*.pdf'                     # which snapshots hold a matching file
rp local.diff <old-id> <new-id>           # what changed between two snapshots
```

`latest` works in place of an ID. The [backups page](#add-the-backups-page) does the same in a browser.

## Choose what is backed up

| Data | Local (daily) | Cloud (Sunday) |
|---|---|---|
| The `fast` and `primary` drives: photos, Copyparty files, every stack's data | Yes | Only the paths you add |
| Database dumps (`stack_dumps_dir`) | Yes | Yes |
| Copyparty's config | Yes | Yes |
| `/opt/stacks` (rendered compose and `.env` files, scripts) | No: a deploy writes it again | Yes |
| The restic password, rclone login, alert and Cloudflare tokens | No | No |

A host with no `fast` or `primary` drive backs up the Ansible user's home in place of the drives.

Each backup has its list of paths, `restic_local_paths` and `restic_cloud_paths`, and both share one list of what to leave out. Add to the defaults:

```yaml
restic_local_extra_paths:
  - /home/pi/notes
restic_cloud_extra_paths:
  - "{{ immich_photos_dir }}"              # upload Immich's photos too
restic_extra_excludes:                     # left out of both backups, in restic's own syntax; quote each line
  - "**/*.iso"
  - "!/mnt/primary/downloads/keep.iso"     # "!": put back what an earlier line left out
```

The finished lists on the host are `profiles.yaml` (`source`) and `restic-excludes.txt`, both in `/opt/stacks/scripts`.

After the path list changes, the next run reads every file again: slower, but unchanged content is stored only once. A removed path stays restorable until its last snapshot ages out.

The local backup must cover every stack's data folders, the lines of its `.env.j2` whose name ends in `_DIR`. The deploy fails when one of them, or an encrypted folder, lies outside every local path, so data moved to a drive without a role cannot drop out unnoticed. To leave a folder out on purpose, add that folder itself, not one above it, to `restic_extra_excludes`.

A stack leaves out what a restore rebuilds with its `backup-exclude.j2`, one path per line, and dumps a live database with its `dump.sh` ([extending.md](./extending.md)). Each shipped stack's README lists what it leaves out; Caddy's certificates and Tinyauth's OIDC keys are left out too, and both are made again.

### Root-only files

The backup jobs run as the Ansible user, which cannot read root-only files such as a container's secrets. systemd gives each job the Linux capability `CAP_DAC_READ_SEARCH` ("read any file") for as long as it runs. A backup you run by hand with `resticprofile` does not have it, so it ends with [exit 3](#a-job-ends-with-exit-3): start the job instead (`sudo systemctl start backup-local`).

## Set up the cloud repository

`restic_cloud_repository` is any restic repository; the deploy sets up two: Google Drive (`rclone:gdrive:/<path>`) and SFTP (`sftp:<user>@<host>:/<path>`). Google Drive goes through rclone, whose login needs a browser, so the token comes from the vault.

```bash
rclone authorize "drive" --drive-scope drive.file   # on your laptop: sign in; it prints a JSON token. drive.file: only files rclone made
just edit vault --all                               # add it as vault_rclone_gdrive_token: '<the JSON>'
just deploy backup --limit pinas                    # writes ~/.config/rclone/rclone.conf on the host
```

The deploy writes `rclone.conf` only when it is missing, because rclone saves refreshed tokens into it.

SFTP (`sftp:backup@server:/srv/restic`) uses the Ansible user's SSH setup: a key without a passphrase and the server in `~/.ssh/known_hosts`, or the job waits on a prompt and fails.

## Check the cloud repository

Nothing checks it on a schedule, since a check reads it over the network. Run one now and then:

```bash
rp cloud.check --read-data-subset=5%      # the structure, plus a 5% sample of the stored data
```

## Add the backups page

Add `backups` to the host's `stacks` and deploy `caddy,tinyauth,backups` for [Backrest](https://garethgeorge.github.io/backrest/) at `https://backups.<first caddy_private_domains entry>`: each repository's snapshots, the files in them, search, downloads and restores. Its own docs cover the page. Job results stay in `just backups`.

- It needs `backup_local_enabled` and the `caddy` and `tinyauth` stacks. It shows the cloud repository too when that is a Google Drive one.
- The people `app_users` names for `backups` can download and restore any backed-up file ([login.md](./login.md#decide-who-may-open-an-app)).
- Backrest restores only into a new folder: restore next to the original (`/mnt/primary/shared/files-restored`), then move what you need. Files keep their owners and permissions. A host with no data drive offers the restore as a download instead.

## Keep an offline copy

`restic copy` copies snapshots into a second repository, such as a drive you unplug and keep elsewhere. Create it once, with the first one's chunker settings so the same data is stored once:

```bash
# -r: the new repository; --from-repo: the one to copy from; each takes its own password option
restic -r /mnt/offline/restic-repo init \
  --password-file ~/.restic-password \
  --from-repo /mnt/backup/restic-repo --from-password-file ~/.restic-password \
  --copy-chunker-params
```

Then copy the new snapshots whenever the drive is plugged in:

```bash
restic -r /mnt/offline/restic-repo copy \
  --password-file ~/.restic-password \
  --from-repo /mnt/backup/restic-repo --from-password-file ~/.restic-password
```

## Limits

- Lose `vault_restic_password` and no repository opens: keep a copy in your password manager, since no backup holds it.
- A job missed while the host was off runs at the next boot. A backup that finds an [encrypted folder](./encryption.md) locked is skipped, not failed, and sends no alert of its own (the [unlock alert](./encryption.md#unlock-after-a-boot) and `backup-stale` do); `just backups` shows it as `SKIPPED`, and unlocking runs it once. A backup that ran or failed is not run again by an unlock.
- The local repository is one copy on one drive. A damaged piece is found by the monthly check, up to a month later, and is rebuilt only from files still on the data drive. Times are in the host's `timezone`.
- A cloud-only host keeps its dumps in `/var/lib/backup-work` on the root drive, and nothing checks its repository.
- Only a job counts as a good run: a backup run by hand with `resticprofile` does not touch its file in `/var/lib/backup`.
- A job is stopped after 23 hours, so a stalled drive or network cannot hold the repository lock past the next run.

## If it breaks

A failed job alerts "backup failed" with the first errors of that run; its whole log is `journalctl -u <job>`. `just backups pinas` shows it as `FAILED` until its next run or a reboot, and lists the week's alerts. `is not a mounted filesystem` is a missing drive ([drives.md](./drives.md#if-it-breaks)); with `it is locked` added (resticprofile run by hand), run `just unlock pinas`. A job started with `systemctl start` while a folder is locked is skipped without a message: `just backups pinas` shows it as `SKIPPED`.

### `ERROR: dump script <name> failed`

A stack's dump failed, usually because its container is stopped. The "dump failed" alert names the stack. The backup still saved everything else, with that stack's older dumps, and its job counts as a success. Start the stack again, or take it out of `stacks`.

### `the drive holding <repository> is <N>% full`

The local backup stops at 95%, because a prune needs room to work. Free space, or keep fewer snapshots with `restic_local_keep`.

### A job ends with exit 3

restic could not read some files. The snapshot is saved, nothing is pruned, and the job alerts. An `input/output error` on a file means the drive damaged it: delete it, then [restore it](./recover.md#1-restore-files-or-a-folder) from the newest snapshot that has it, before that snapshot expires. Delete it first because restic reads a file it restores over, to keep its unchanged parts, and the damaged one fails or hangs. For any other error, leave the file out with `restic_extra_excludes`, or fix its permissions. `permission denied` on many files means the backup did not run as its job ([root-only files](#root-only-files)).

### `backup-check failed`

A piece of the local repository is damaged; the alert comes only on the day of the check. Drop the piece from the index; the next backup stores again the files still on the data drive unchanged, and ends with one exit 3. Older versions and deleted files that lived only in that piece are gone: the repository keeps one copy of each piece. Then check again:

```bash
journalctl -u backup-check                     # the damaged pack's ID
rp local.repair packs <pack-id>                # drop it from the index
sudo systemctl start --no-block backup-check   # after the next backup: read all of it again
```

If that check fails too, only old snapshots held the file: step 5 of restic's [troubleshooting page](https://restic.readthedocs.io/en/stable/077_troubleshooting.html) takes it out of them.

### `No run within its limit`

The "backup stale" alert: a job (a backup, or the local check) has had no good run for longer than its limit. When it failed, a "backup failed" alert came before this one. Otherwise the host was off, the timers are stopped (a restore stops them; a deploy that includes the `backup` role starts them), or the first run was never started. [Start the job now](#check-backup-status) (the check is `backup-check`); the alert repeats each morning until it has run well once.

### `403 RATE_LIMIT_EXCEEDED` from Google Drive

rclone's Google client is shared by every rclone user. The next weekly run usually passes.

### The cloud backup fails with an auth error

Google expires the token after 7 days for an app in "Testing" status, and after 6 months unused. Make a new token as in [Set up the cloud repository](#set-up-the-cloud-repository), delete `~/.config/rclone/rclone.conf` on the host, and deploy.

### Every backup fails after `vault_restic_password` changed

A repository opens only with the password it was made with. The deploy kept the replaced file beside the new one as `~/.restic-password.<number>.<date>~`: copy it back over `~/.restic-password`, and put the old value back in the vault.

### The backups page logs `URI changed while external config omits guid`

Backrest remembers each repository's address, and `restic_repo_path` or `restic_cloud_repository` changed. Delete that memory, which holds only the page's own history, and deploy the page again:

```bash
cd /opt/stacks/backups && docker compose down && docker volume rm backups_data   # on the host: stop the page, delete its record
just deploy backups --limit pinas                                               # on your laptop
```

<details>
<summary>Exclude order</summary>

- Your lines come after the built-in ones (`ansible/roles/backup/templates/restic-excludes.txt.j2`), so a `!` line can undo a default. The syntax is [restic's](https://restic.readthedocs.io/en/stable/040_backup.html#excluding-files), not gitignore's: `!` cannot bring back a file inside a folder left out whole.
</details>
