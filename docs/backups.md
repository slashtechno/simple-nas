# Backups

Copies of your data that a server makes by itself: every day to a second drive, and every week to the cloud. Both are off until you set `backup_local_enabled` or `backup_cloud_enabled`, and you can use either alone. Settings: `just settings backup` and `just settings restic`. To get something back, see [recover.md](./recover.md).

You need `vault_restic_password`, which `just setup` creates. **Keep a copy of it in your password manager.** Without it no backup can be opened, and no backup contains it.

## How it works

```mermaid
flowchart LR
  D["Database dumps"] --> L
  F["The fast and primary drives"] --> L[("Local backup<br/>on the backup drive<br/>daily, 02:00")]
  D --> C[("Cloud backup<br/>weekly, Sunday 04:00")]
  O["/opt/stacks and<br/>Copyparty's config"] --> C
  L --> K["Monthly check<br/>reads all of it"]
```

[restic](https://restic.readthedocs.io/) makes the backups, and [resticprofile](https://creativeprojects.github.io/resticprofile/) runs it with your settings. Each run saves a **snapshot**: your files as they were at that moment. The snapshots are kept in a **repository**, which stores identical data only once. `restic_local_keep` and `restic_cloud_keep` say how long old snapshots stay.

A copy of a running database's files can be broken, so each app with a database has a `dump.sh` that exports it to a file just before the backup.

The local backup has the data of all your apps, but a fire or a theft takes it together with the server. The cloud backup survives that. It leaves out your photos and other files until you add them.

## Switch backups on

1. Set one or both in `config/host_vars/pinas/vars.yml`. The local backup needs a drive with the role `backup` ([drives.md](./drives.md)). Give every server its own cloud path, because two servers that share one can block each other's backups.

   ```yaml
   backup_local_enabled: true
   backup_cloud_enabled: true
   restic_cloud_repository: "rclone:gdrive:/pinas-backups"
   ```

2. If you use the cloud backup, [set up the cloud repository](#set-up-the-cloud-repository).
3. Deploy. This also creates the repositories.

   ```bash
   just deploy '' --limit pinas
   ```

4. Start the first run yourself, on the server. The first local backup reads everything, which can take hours.

   ```bash
   sudo systemctl start --no-block backup-local   # --no-block: return at once; the backup goes on after you log out
   sudo systemctl start --no-block backup-cloud   # only if the cloud backup is on
   sudo systemctl start --no-block backup-check   # waits for the backup, then reads all of it back
   journalctl -u backup-local -f                  # -f: follow the log; Ctrl-C stops following, not the backup
   ```

To get a message on your phone when a backup fails or is late, set `system_alert_to` ([alerts.md](./alerts.md)).

## Check backup status

```bash
just backups pinas   # when each job last worked, this week's alerts, and when each runs next
```

| It says | Meaning |
|---|---|
| `ok` | The last run worked. |
| `FAILED` | The last run failed. See [If it breaks](#if-it-breaks). |
| `SKIPPED` | An [encrypted folder](./encryption.md) was locked or its drive was missing, so the backup did not run. It runs when you unlock the folder. |
| `LATE` | It has not worked for [too long](#no-run-within-its-limit). |

On the server, you can read a job's log or run it now:

```bash
journalctl -u backup-local -n 100    # the last 100 lines; also backup-cloud, backup-check
sudo systemctl start backup-local
```

## Inspect a snapshot

These commands run on the server and use the short name `rp`, which you [set once per session](./recover.md#before-you-start). For the cloud backup, write `cloud` in place of `local`. The [backups page](#add-the-backups-page) shows the same in a browser.

```bash
rp local.snapshots                        # every snapshot and its ID
rp local.ls latest /mnt/primary/shared    # the files in a folder, in the newest snapshot
rp local.find '*.pdf'                     # which snapshots have a matching file
rp local.diff <old-id> <new-id>           # what changed between two snapshots
```

## Choose what is backed up

| Data | Local | Cloud |
|---|---|---|
| Everything on the `fast` and `primary` drives | Yes | Only the folders you add |
| Database dumps | Yes | Yes |
| Copyparty's share links | Yes | Yes |
| `/opt/stacks`, with each app's Compose files and `.env` | No, a deploy writes it again | Yes |

A server with no `fast` or `primary` drive backs up the Ansible user's home folder instead.

To add folders, or leave some out, set these in the server's `vars.yml`:

```yaml
restic_local_extra_paths:
  - /home/pi/notes
restic_cloud_extra_paths:
  - /mnt/primary/appdata/immich/photos     # upload Immich's photos too
restic_extra_excludes:                     # left out of both backups; quote each line
  - "**/*.iso"
  - "!/mnt/primary/downloads/keep.iso"     # "!": keep this one after all
```

The excludes use [restic's own syntax](https://restic.readthedocs.io/en/stable/040_backup.html#excluding-files). A `!` line can't bring back a file from a folder that is left out as a whole.

To leave out a folder of one app, list it in the app's Compose file under [`x-not-backed-up`](./apps.md#keep-its-data-backed-up). The apps that come with this repo already do this for caches and live databases.

If the local backup would miss a folder that an app writes to, the deploy stops and names it. Move the data to a drive that is backed up, add the folder to `restic_local_extra_paths`, or leave it out in one of the two ways above. In `restic_extra_excludes`, write exactly the folder that the message names.

To see the final lists on the server, look at `profiles.yaml` and `restic-excludes.txt` in `/opt/stacks/scripts`.

### Root-only files

Some apps have files that only root can read. The backup jobs run as the Ansible user, and systemd gives them permission to read every file. A backup that you start with `resticprofile` does not have that permission and misses those files, so start the job instead: `sudo systemctl start backup-local`.

## Set up the cloud repository

For **Google Drive**, set `restic_cloud_repository` to `rclone:gdrive:/<folder>`. The server signs in with a token, which you create on your laptop because it needs a browser:

```bash
rclone authorize "drive" --drive-scope drive.file   # sign in; it prints a token as JSON. drive.file: access only to files rclone made
just edit vault --all                               # add it as vault_rclone_gdrive_token: '<the JSON>'
just deploy backup --limit pinas
```

For **another server over SSH**, use `sftp:<user>@<server>:/<path>`. The Ansible user needs an SSH key without a passphrase for that server, and must have connected to it once, so that its host key is known.

Nothing checks the cloud repository for damage by itself, because that means downloading it. Check part of it now and then, on the server:

```bash
rp cloud.check --read-data-subset=5%      # its structure, and a random 5% of the data
```

## Add the backups page

[Backrest](https://garethgeorge.github.io/backrest/) is a web page where you can look through the snapshots, search them, and download or restore files. It needs the local backup, `caddy` and `tinyauth`. Add `backups` to the server's `stacks`, then deploy:

```bash
just deploy caddy,tinyauth,backups --limit pinas
```

It opens at `https://backups.<private domain>`, and also shows the cloud backup if that is on Google Drive. Anyone who may open this page can read every file in the backups ([who may open an app](./login.md#decide-who-may-open-an-app)).

Backrest restores only into a new folder. Choose one beside the original, such as `/mnt/primary/shared/files-restored`, and move the files you need from there.

## Keep an offline copy

You can copy the snapshots to a drive that you unplug and keep somewhere else. [Prepare the drive](./drives.md#prepare-a-drive), but don't add it to `drives`. Do the rest on the server. Each time you plug it in, mount it:

```bash
sudo mkdir -p /mnt/offline
sudo mount /dev/disk/by-uuid/<uuid> /mnt/offline   # sudo blkid shows the UUID
```

The first time, create a repository on it. It uses the same password as the local backup:

```bash
sudo chown "$USER:" /mnt/offline   # so that you can write to the drive
# -r: the new repository; --from-repo: the one to copy from
# --copy-chunker-params: split files the same way, so identical data is stored once
restic -r /mnt/offline/restic-repo init \
  --password-file ~/.restic-password \
  --from-repo /mnt/backup/restic-repo --from-password-file ~/.restic-password \
  --copy-chunker-params
```

Then copy the new snapshots, this time and each time you plug the drive in:

```bash
restic -r /mnt/offline/restic-repo copy \
  --password-file ~/.restic-password \
  --from-repo /mnt/backup/restic-repo --from-password-file ~/.restic-password
sudo umount /mnt/offline   # before you unplug the drive
```

To get data back from it, see [recover.md](./recover.md#5-restore-from-the-cloud-or-an-offline-copy).

## Limits

- The local backup is one copy on one drive. If part of it is damaged, the monthly check finds out, which can be a month later.
- A run that was missed because the server was off starts at the next boot.
- A job that is still running after 23 hours is stopped and counts as failed.

## If it breaks

When a job fails, the alert "backup failed" quotes its first errors. The full log is `journalctl -u backup-local`, or the name of the job in the alert.

If the log says a drive `is not a mounted filesystem`, the drive is missing ([drives.md](./drives.md#if-it-breaks)). If it adds `it is locked`, unlock the encrypted folders with `just unlock pinas`.

### `ERROR: dump script <name> failed`

The database of that app was not exported, usually because its container is stopped. Everything else was backed up, along with the app's older dumps. Start the app again, or take it out of `stacks` if you no longer use it.

### `the drive holding <repository> is <N>% full`

The local backup stops when its drive is 95% full, because restic needs free space to delete old snapshots. Free some space on the drive. To need less from then on, lower the numbers in `restic_local_keep`.

### A job ends with exit 3

restic could not read some files. It saved everything else, and did not delete any old snapshots. The log names the files:

- **`input/output error`**: the drive has damaged the file. Delete the file first, because a restore over it would try to read it and fail. Then [restore it](./recover.md#1-restore-files-or-a-folder) from the newest snapshot that has it, before that snapshot is deleted.
- **`permission denied` on many files**: the backup was started by hand and not as its job ([root-only files](#root-only-files)).
- **Anything else**: fix the file's permissions, or leave it out with `restic_extra_excludes`.

### `backup-check failed`

If the log says `The repository contains damaged pack files`, part of the local repository is damaged. A pack is one of the files that restic stores your data in. The backup drive may be failing, so first [check it](./drive-health.md#read-a-drives-smart-counters), and replace it if it is.

Otherwise remove the damaged part. The next backup saves those files again if they are still on the data drive. That backup ends once with exit 3. Older versions and deleted files that were only in the damaged part are lost. On the server, with the short name [`rp`](./recover.md#before-you-start):

```bash
journalctl -u backup-check                     # shows the ID of the damaged pack
rp local.repair packs <pack-id>                # remove it, and keep what can still be read; leaves a copy of the pack in the current folder
sudo systemctl start backup-local              # save the files again; it returns when it is done
sudo systemctl start --no-block backup-check   # check everything again, which can take hours
```

If the second check fails too, only old snapshots are affected. This removes the damaged files from them, and keeps the rest of each snapshot ([restic's own explanation](https://restic.readthedocs.io/en/stable/077_troubleshooting.html)):

```bash
rp local.repair snapshots --forget   # --forget: delete the damaged originals of the snapshots it repaired
```

### `No run within its limit`

The alert "backup stale" means that a job has not worked for too long: 30 hours for the local backup, 8 days for the cloud backup, 5 weeks for the monthly check. It comes every morning until the job works again.

If the job failed, an alert "backup failed" came before this one. Otherwise the server was off, an encrypted folder stayed locked, the first run was never started, or the timers were stopped for a restore. A deploy of `backup` starts the timers again. Then [run the job now](#check-backup-status).

### `403 RATE_LIMIT_EXCEEDED` from Google Drive

Google limits how many requests all rclone users together can make. The next weekly run usually works.

### The cloud backup fails with an auth error

The Google token has expired. This happens after 6 months without use, or after 7 days if you use a Google app of your own that is in "Testing" status. [Create a new token](#set-up-the-cloud-repository) and put it in the vault. Then delete `~/.config/rclone/rclone.conf` on the server, because a deploy never replaces that file, and deploy.

### Every backup fails after `vault_restic_password` changed

A repository opens only with the password it was created with. The deploy kept the old password on the server, in a file named `~/.restic-password.<number>.<date>~`. Put it back on the server, and then put the same password back in the vault, or the next deploy replaces it again:

```bash
ls -la ~/.restic-password*                                 # the kept copy is the one with a date in its name
cp ~/.restic-password.<number>.<date>~ ~/.restic-password
cat ~/.restic-password                                     # the password to put in the vault, as vault_restic_password
```

### The backups page logs `URI changed while external config omits guid`

Backrest remembers the address of each repository, and yours has changed. Delete what it remembers, which does not touch the backups, and deploy the page again:

```bash
cd /opt/stacks/backups && docker compose down && docker volume rm backups_data   # on the server
just deploy backups --limit pinas                                               # on your laptop
```
