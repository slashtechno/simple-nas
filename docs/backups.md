# Backups

[restic](https://restic.readthedocs.io/) snapshots, run by [resticprofile](https://creativeprojects.github.io/resticprofile/) from systemd timers. Switches: `backup_local_enabled` and `backup_cloud_enabled` (both off). Settings: `just settings restic` and `just settings backup`. Needs: `vault_restic_password`; for the local backup a `backup` drive with a `uuid` ([drives.md](./drives.md)); for the cloud backup `restic_cloud_repository`. Getting data back is [recover.md](./recover.md).

## How it works

```mermaid
flowchart LR
  D["dump.sh of each stack with a database"] --> S["service dumps"]
  F["fast and primary drives"] -->|"daily 02:00"| L[("local repository on the backup drive")]
  S --> L
  S -->|"Sunday 04:00"| C[("cloud repository")]
  O["/opt/services and Copyparty's config"] --> C
  L -->|"Saturday 05:00"| K["check: structure and a 5% sample"]
```

The two backups are not nested. The local one holds the data drives, so it restores a file or a drive. The cloud one is small by default: the dumps and the rendered files, enough to rebuild the apps but not your photos, until you add paths to it. A live database is never copied as files; its stack's `dump.sh` writes a dump first and the backup takes that.

Every job first checks that each data drive is mounted and each [encrypted folder](./encryption.md) unlocked, and stops otherwise: a snapshot of an empty folder would push good ones out. Old snapshots are forgotten only after a backup that succeeded. `backup-stale` (daily 09:00) alerts when the local backup is 30 hours old or a cloud one 8 days.

## Switch backups on

1. Set either or both in `config/host_vars/<host>/vars.yml`. Give each host its own cloud path: a prune locks the repository against other hosts.

   ```yaml
   backup_local_enabled: true
   backup_cloud_enabled: true
   restic_cloud_repository: "rclone:gdrive:/pinas-backups"
   ```

2. For Google Drive, [set up the cloud repository](#set-up-the-cloud-repository) first.
3. Deploy. It creates each repository that is new.

   ```bash
   just deploy '' --limit pinas
   ```

4. Start the first local backup by hand on the host. It reads and hashes everything: hours for hundreds of GB over USB. The timer does not start a second copy while it runs.

   ```bash
   sudo systemctl start --no-block backup-local   # --no-block: return at once; the job keeps going after you log out
   journalctl -u backup-local -f                  # -f: follow its output; Ctrl-C stops following, not the backup
   ```

Every repository's password is `vault_restic_password` (`just edit vault --all`); `just setup` makes a random one. Keep a copy in your password manager: no backup holds it. To get a phone alert when a job fails, set `system_alert_to` ([alerts.md](./alerts.md)).

Switching both off and deploying removes the timers, scripts and profiles. The repositories, dumps, logs and password file stay.

## Check backup status

```bash
just backups pinas   # each job's last run and result, then when each runs next
```

On the host (`rp` is the alias from [recover.md](./recover.md#before-you-start)):

```bash
journalctl -u backup-local -n 100    # a job's full log; also backup-cloud, backup-check, backup-stale
rp local.snapshots --tag daily       # the snapshots themselves; cloud: rp cloud-1.snapshots --tag weekly
sudo systemctl start backup-cloud    # run a whole job now, with its alert
```

## Inspect a snapshot

```bash
rp local.snapshots                        # every snapshot and its ID
rp local.ls latest /mnt/primary/shared    # the files under a path in the newest snapshot
rp local.find '*.pdf'                     # which snapshots hold a matching file
rp local.diff <old-id> <new-id>           # what changed between two snapshots
```

`latest` works in place of an ID. The [backup viewer](#add-the-backup-viewer) does the same in a browser.

## Choose what is backed up

| Data | Local (daily) | Cloud (Sunday) |
|---|---|---|
| The `fast` and `primary` drives: photos, Copyparty files, every stack's data | Yes | Only the paths you add |
| Database dumps (`service_dumps_dir`) | Yes | Yes |
| Copyparty's config | Yes | Yes |
| `/opt/services` (rendered compose and `.env` files, scripts) | No: a deploy writes it again | Yes |
| The restic password, rclone login, alert and Cloudflare tokens | No | No |

A host with no `fast` or `primary` drive backs up the ansible user's home in place of the drives.

Two lists decide it, one rule per line: `restic_local_rules` and `restic_cloud_rules`. Add to the defaults with `restic_local_extra_rules` and `restic_cloud_extra_rules`; setting a main list replaces its default. The deploy fails on a line that is none of these three forms.

```yaml
restic_local_extra_rules:
  - /home/pi/notes                          # a path: back it up
  - "- **/*.iso"                            # "- " and a pattern: leave it out (quote these lines)
  - "- !/mnt/primary/downloads/keep.iso"    # "- !": put back what an earlier line left out
restic_cloud_extra_rules:
  - "{{ immich_photos_dir }}"               # upload Immich's photos too
```

The local backup must cover every stack's data. A stack's data folders are the lines of its `.env.j2` whose name ends in `_DIR`. With the local backup on, the deploy fails when one of them, or an encrypted folder, lies outside every local path, so data moved to a drive without a role cannot drop out unnoticed. To leave a folder out on purpose, add `"- /that/folder"` to `restic_local_extra_rules`. With the cloud backup on, each deploy prints the stack data the cloud leaves out.

A stack leaves out what a restore rebuilds with its `backup-exclude.j2`, one path per line, and dumps a live database with its `dump.sh` ([extending.md](./extending.md)). Shipped stacks leave out Immich's and Garage's live databases (dumped), Gitea's SSH host keys, Caddy's certificates, Tinyauth's OIDC keys, Copyparty's thumbnails and salts, Scrutiny's history and Crafty's own backup archives.

### Root-only files

The backup runs as the ansible user, but only root can read some files, such as a container's secrets. With `backup_read_all_files: true` it runs its own copy of restic, `/usr/local/bin/restic-backup`, with the Linux capability `cap_dac_read_search` ("read any file"). The cost: whoever runs commands as the ansible user can read any file on the host through that copy, without sudo. Each deploy copies restic again, so an apt upgrade is picked up. With `false` the packaged restic runs and each root-only file makes a run [exit 3](#a-job-ends-with-exit-3); every drive's `lost+found` is one.

## Set up the cloud repository

`restic_cloud_repository` picks the backend by its prefix. Google Drive (`rclone:gdrive:/<path>`) goes through rclone, whose login needs a browser, so the token comes from the vault.

```bash
rclone authorize "drive" --drive-scope drive.file   # on your laptop: sign in; it prints a JSON token. drive.file: only files rclone made
just edit vault --all                               # add it as vault_rclone_gdrive_token: '<the JSON>'
just deploy backup --limit pinas                    # writes ~/.config/rclone/rclone.conf on the host
```

The deploy writes `rclone.conf` only when it is missing, because rclone saves refreshed tokens into it.

SFTP (`sftp:backup@server:/srv/restic`) uses the ansible user's SSH setup: a key without a passphrase and the server in `~/.ssh/known_hosts`, or the job waits on a prompt and fails.

## Check the cloud repository

Nothing checks it on a schedule, since a check reads it over the network. Run one now and then:

```bash
rp cloud-1.check --read-data-subset=5%    # the structure, plus a 5% sample of the stored data
```

## Add the backup viewer

Add `backups` to the host's `stacks` and deploy for a read-only page at `https://backups.<first caddy_private_domains entry>`: job results, the backup drive's free space, snapshots, diffs, file search, browsing and downloads. Beside each file it shows the command that restores it, to run on the host.

- It needs `backup_local_enabled` and the `caddy` and `tinyauth` stacks: it has no login of its own.
- Only `backup_viewer_users` get in, and they can download any backed-up file.
- It mounts the repository read-only and never locks it, so it cannot change or block a backup.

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

- Lose `vault_restic_password` and no repository opens. Start a new one.
- With the default rules the cloud holds no photos or Copyparty files.
- A run missed while the host was off is not made up; `backup-stale` reports it. Times are in the host's `timezone`.
- A cloud-only host keeps its dumps and logs in `/var/lib/backup-work` on the root drive, and nothing checks its repository.
- Job times are not settings: they are the `when` fields of `backup_jobs` in `ansible/roles/backup/vars/main.yml`, in systemd's calendar format.

## If it breaks

A failed job alerts "backup failed" and names its log: `journalctl -u <job>`. `just backups pinas` shows the last line of the error.

### `is not a mounted filesystem`

A drive is missing: [drives.md](./drives.md#a-backup-jobs-log-says-the-backup-drive-is-not-a-mounted-filesystem). When the message adds `it is locked`, run `just unlock pinas` ([encryption.md](./encryption.md)).

### `the drive holding <repository> is <N>% full`

The local backup stops at 95%, because a prune needs room to work. Free space, or keep fewer snapshots with `restic_local_keep`.

### "backup stale: No backup within its limit"

No backup finished in time: the host was off, a timer is stopped, or every run fails. Read `just backups pinas`.

### A job ends with exit 3

restic could not read some files. The snapshot is saved, nothing is pruned, and the job alerts. Leave the file out with a `"- "` rule or fix its permissions. With `backup_read_all_files: false` every [root-only file](#root-only-files) does this.

### `403 RATE_LIMIT_EXCEEDED` from Google Drive

rclone's Google client is shared by every rclone user. The cloud job already sends few requests (`restic_cloud_rclone_args`); the next weekly run usually passes.

### The cloud backup fails with an auth error

Google expires the token after 7 days for an app in "Testing" status, and after 6 months unused. Make a new token as in [Set up the cloud repository](#set-up-the-cloud-repository), delete `~/.config/rclone/rclone.conf` on the host, and deploy.

### Every backup fails after `vault_restic_password` changed

A repository opens only with the password it was made with. The deploy kept the replaced file beside the new one as `~/.restic-password.<number>.<date>~`: copy it back over `~/.restic-password`, and put the old value back in the vault.

### A job is stopped after `restic_command_timeout`

A stalled drive or network would otherwise hold the repository lock past the next run. resticprofile removes a stale lock left by a killed restic. The restic cache (`restic_cache_dir`) is safe to delete.

<details>
<summary>Rule order and snapshot groups</summary>

- Your `- ` lines come after the built-in excludes (`ansible/roles/backup/templates/restic-excludes-*.txt.j2`), so `- !` can undo a default. The syntax is [restic's](https://restic.readthedocs.io/en/stable/040_backup.html), not gitignore's: `- !` cannot bring back a file inside a folder left out whole.
- Built in: `**/.cache`, the restic cache, the repository itself, the encrypted copy of each encrypted folder except its `gocryptfs.conf`, Docker's storage when `docker_data_root` is set, and the logins, which a deploy writes again from the vault.
- In the cloud each path is its own profile and snapshot group: `cloud-1` is the dumps, then one per path. A `- ` line applies to all of them. All share one repository, so any `cloud-<n>` reads every snapshot.
- restic groups snapshots by host and paths. Adding or removing a path line starts a new group; the old one keeps its snapshots until you remove them. A `- ` line never splits a group.

  ```bash
  rp local.snapshots --group-by host,paths   # one block per group
  rp local.forget <snapshot-id> --prune      # remove one snapshot and free its space
  ```

</details>
