# Backups

A server can copy its data every day to a second drive, and every week to the cloud. Both backups are off until you set `backup_local_enabled` or `backup_cloud_enabled`, and you can use either alone. Settings: `just settings backup` and `just settings restic`. To get something back, see [recover.md](./recover.md).

You need `vault_restic_password`, which `just setup` creates. **Keep a copy of it in your password manager.** Without it no backup can be opened, and no backup contains it.

## How it works

[restic](https://restic.readthedocs.io/) makes the backups, and [resticprofile](https://creativeprojects.github.io/resticprofile/) runs it with your settings. Each run saves a **snapshot**: your files as they were at that moment. The snapshots are kept in a **repository**, which stores identical data only once. `restic_local_keep` and `restic_cloud_keep` say how long old snapshots stay. Once a month, a check reads the whole local repository to find damage.

Copying a running database's files can give a broken copy, so each app with a database has [a `dump.sh`](#dump-a-database) that exports it to a file just before the backup.

A systemd timer starts each backup. Its scripts and lists are in `/opt/stacks/scripts` on the server, and each app's `dump.sh` is in the app's folder, `/opt/stacks/<app>`. A run goes like this:

1. If an encrypted folder is locked, the run is skipped, and starts when you unlock the folder.
2. `backup-before.sh` checks that every drive is mounted, and stops the backup if one is missing. Then it runs each app's `dump.sh`.
3. restic copies the folders in `profiles.yaml`, without what `restic-excludes.txt` lists.
4. If every file could be read, restic deletes the snapshots that are older than you want to keep.
5. If anything failed, you get an [alert](./alerts.md). A separate job checks every morning that no backup is late.

A fire or a theft takes the local backup together with the server. The cloud backup survives that, but it leaves out your photos and other files until you [add them](#choose-what-is-backed-up).

## Switch backups on

1. Set one or both in `config/host_vars/pinas/vars.yml`. The local backup needs a drive with the role `backup` ([drives.md](./drives.md)). Give every server its own cloud path, because servers that share one can block each other's backups.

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
| `ok` | The last run worked. An app's database export can still have failed: look for `dump failed` in the alerts below it. |
| `FAILED` | The last run failed. See [If it breaks](#if-it-breaks). |
| `SKIPPED` | An [encrypted folder](./encryption.md) was locked or its drive was missing. The backup runs when you unlock the folder. |
| `LATE` | It has not worked for [too long](#no-run-within-its-limit). |

On the server, you can read a job's log or run it now:

```bash
journalctl -u backup-local -n 100    # the last 100 lines; also backup-cloud, backup-check
sudo systemctl start backup-local
```

## Inspect a snapshot

Run these on the server, with the [short name `rp`](./recover.md#before-you-start). For the cloud backup, write `cloud` in place of `local`. The [backups page](#add-the-backups-page) shows the same in a browser.

```bash
rp local.snapshots                        # every snapshot and its ID
rp local.ls latest /mnt/primary/shared    # the files in a folder, in the newest snapshot
rp local.find '*.pdf'                     # which snapshots have a matching file
rp local.diff <old-id> <new-id>           # what changed between two snapshots
```

## Choose what is backed up

| Data | Local | Cloud |
|---|---|---|
| The `fast` and `primary` drives, except [what is left out](#what-is-left-out) | Yes | Only the folders you add |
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

If a folder in `restic_local_extra_paths` or `restic_cloud_extra_paths` doesn't exist, the backup saves everything else, [ends with exit 3](#a-job-ends-with-exit-3) and sends an alert.

To leave out a folder of one app, list it in the app's Compose file under [`x-not-backed-up`](./apps.md#keep-its-data-backed-up). The apps that come with this repo already do this.

If an app writes to a folder outside everything the local backup copies, the deploy stops, names the folder and says what to do. It doesn't notice a folder that one of your own exclude patterns leaves out. With only the cloud backup on, it doesn't check at all, so add the apps' folders to `restic_cloud_extra_paths` yourself.

### Back up only one folder of an app

Leave out everything in the app's folder, and then bring one folder back. `x-not-backed-up` can only leave things out, so this goes in the server's `vars.yml`, with the paths on the server:

```yaml
restic_extra_excludes:
  - "/mnt/fast/appdata/myapp/*"       # /*: everything in the folder. Without it, the next line does nothing
  - "!/mnt/fast/appdata/myapp/keep"   # except this folder; it must come second
```

**A folder that the app adds later is left out too, without a warning.** If you can, list the folders you don't need under `x-not-backed-up` instead.

For a folder deeper down, such as `a/b`, open each level in turn: `myapp/*`, `!myapp/a`, `myapp/a/*`, `!myapp/a/b`, each with the full path.

### What is left out

- Every folder named `.cache`, and restic's own cache.
- The live files of a database that has a dump, and whatever else an app lists under `x-not-backed-up`. To see an app's list, run `just facts myapp` on the laptop and look at `left_out_of_backup`.
- Docker's images and named volumes.
- The encrypted copy of an encrypted folder. The backup has the readable files instead, and the `gocryptfs.conf`.
- The passwords of the backup and of the alerts, which are in your vault, and the Google Drive login.
- Your own `restic_extra_excludes`.
- The root drive, except for what the table names.

`restic-excludes.txt` in `/opt/stacks/scripts` on the server has the full list, and `profiles.yaml` the folders that are copied.

### Root-only files

The backup jobs can read every file, including those that only root can read. A backup that you start by hand with `resticprofile` misses root's files, so start the job instead: `sudo systemctl start backup-local`.

## Dump a database

A copy of a running database's files may not work. So an app with a database needs a `dump.sh` in its folder, which runs before every backup and saves the data to a file. The backup runs the `dump.sh` in every folder under `/opt/stacks`, also for an app that you run by hand there. If backups are on, the deploy stops for an app with Postgres, MySQL or MariaDB that has none. **It can't see SQLite**, which many small apps use, so check that yourself.

For Postgres, change the four names at the top:

```bash
#!/bin/bash
# config/stacks/myapp/dump.sh
set -euo pipefail
STACK=myapp           # the app's folder name
CONTAINER=myapp_db    # the database's container_name in compose.yml
DB_USER=myapp         # its POSTGRES_USER
DB_NAME=myapp         # its POSTGRES_DB
DUMP="$1/$STACK-db-$(date +%Y%m%dT%H%M%S).sql.gz"   # $1 is the folder for this app's dumps

# After an unlock the database may still be starting: wait up to 2 minutes.
timeout 120 bash -c "until docker exec $CONTAINER pg_isready --quiet --username=$DB_USER; do sleep 2; done"
# --clean --if-exists: a restore replaces the tables that are there.
docker exec "$CONTAINER" pg_dump --clean --if-exists --username="$DB_USER" "$DB_NAME" | gzip > "$DUMP.tmp"
mv "$DUMP.tmp" "$DUMP"   # only a finished dump gets the name that is kept
```

For a database in a container of its own, leave its files out of the backup, in `compose.yml`:

```yaml
  myapp_db:
    image: postgres:17.6
    container_name: myapp_db
    volumes:
      - ${FAST}/appdata/myapp/postgres:/var/lib/postgresql/data
    x-not-backed-up:
      - /var/lib/postgresql/data   # the path inside the container, as in the volume above
```

For another database, such as MariaDB, replace `pg_isready` and `pg_dump` with that database's commands for waiting and exporting.

For SQLite, use the app's own backup command if it has one, as `ansible/stacks/gitea/dump.sh` does. If not, stop the app while you copy its folder:

```bash
#!/bin/bash
# config/stacks/myapp/dump.sh
set -euo pipefail
STACK=myapp       # the app's folder name
CONTAINER=myapp   # its container_name
DATA=/data        # its data folder, inside the container
DUMP="$1/$STACK-data-$(date +%Y%m%dT%H%M%S).tar.gz"

if [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER")" = true ]; then
  trap 'docker start "$CONTAINER" >/dev/null' EXIT   # start it again, also when the copy fails
  docker stop "$CONTAINER" >/dev/null
fi
docker cp "$CONTAINER:$DATA" - | gzip > "$DUMP.tmp"
mv "$DUMP.tmp" "$DUMP"
```

This dump is a copy of the app's whole folder, and the newest 3 dumps of each app are kept. Use it only for an app with little data.

The backup also copies the live SQLite file, because it is in the app's folder. Restore from the dump, not from that copy.

Deploy the app, run a backup on the server, and check that the dump is not almost empty:

```bash
sudo systemctl start backup-local               # dumps the databases, then backs up; returns when it is done
ls -lh /mnt/backup/stack-dumps/myapp            # with only the cloud backup: /var/lib/backup-work/stack-dumps/myapp
```

To get the data back, see [recover.md](./recover.md#an-app-of-your-own).

If you don't mind losing the database, write only `exit 0` in `dump.sh`, and list the database's folder under `x-not-backed-up`.

## Set up the cloud repository

For **Google Drive**, set `restic_cloud_repository` to `rclone:gdrive:/<folder>`. The server signs in with a token, which you create on your laptop because it needs a browser:

```bash
rclone authorize "drive" --drive-scope drive.file   # sign in; it prints a token as JSON. drive.file: access only to files rclone made
just edit vault --all                               # add it as vault_rclone_gdrive_token: '<the JSON>'
just deploy backup --limit pinas
```

For **another server over SSH**, use `sftp:<user>@<server>:/<path>`. The Ansible user needs an SSH key without a passphrase for that server, and must have connected to it once, so that its host key is known.

The monthly check doesn't read the cloud repository, because that means downloading it. Check part of it now and then, on the server:

```bash
rp cloud.check --read-data-subset=5%      # its structure, and a random 5% of the data
```

## Add the backups page

[Backrest](https://garethgeorge.github.io/backrest/) is a web page where you can browse and search the snapshots, and download or restore files. It needs the local backup, `caddy` and `tinyauth`. Add `backups` to the server's `stacks`, then deploy:

```bash
just deploy caddy,tinyauth,backups --limit pinas
```

It opens at `https://backups.<private domain>`, and also shows the cloud backup if that is on Google Drive. Anyone who may open this page can read every file in the backups ([who may open an app](./login.md#decide-who-may-open-an-app)).

Backrest restores only into a new folder. Choose one beside the original, such as `/mnt/primary/shared/files-restored`, and move the files you need from there.

## Keep an offline copy

You can copy the snapshots to a drive that you unplug and keep somewhere else. [Prepare the drive](./drives.md#prepare-a-drive), but don't add it to `drives`. Then, on the server, mount it each time you plug it in:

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

- The local backup doesn't run while its drive is 95% full.
- The local backup is one copy on one drive, and damage to it can go unnoticed until the next monthly check.
- A run that was missed because the server was off starts at the next boot.
- A job that is still running after 23 hours is stopped and counts as failed.

## If it breaks

The alert "backup failed" quotes the first errors of the job. The full log is `journalctl -u backup-local`, or the name of the job in the alert.

### `ERROR: dump script <name> failed`

The database of that app was not exported, usually because its container is stopped. Everything else was backed up, along with the app's older dumps. Start the app again, or take it out of `stacks` if you no longer use it. For an app that you run by hand, delete its `dump.sh` in `/opt/stacks/<app>`.

### A job ends with exit 3

restic could not read some files, or a folder it should copy doesn't exist. It saved everything else, and did not delete any old snapshots. The log names the files:

- **`input/output error`**: the drive has damaged the file. Delete the file first, because a restore over it would try to read it and fail. Then [restore it](./recover.md#1-restore-files-or-a-folder) from the newest snapshot that has it, before that snapshot is deleted.
- **`permission denied` on many files**: the backup was started by hand and not as its job ([root-only files](#root-only-files)).
- **`does not exist, skipping`**: correct the folder in `restic_local_extra_paths` or `restic_cloud_extra_paths`, or remove it there, and deploy `backup`.
- **Anything else**: fix the file's permissions, or leave it out with `restic_extra_excludes`.

### `backup-check failed`

If the log says `The repository contains damaged pack files`, part of the local repository is damaged. A pack is one of the files that restic stores your data in. The backup drive may be failing, so first [check the drive](./drive-health.md#read-a-drives-smart-counters), and replace it if it is failing.

Otherwise remove the damaged part. The next backup saves those files again if they are still on the data drive, and ends once with exit 3. Older versions and deleted files that were only in the damaged part are lost. On the server, with the short name [`rp`](./recover.md#before-you-start):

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

A repository opens only with the password it was created with. The deploy kept the old password on the server, in a file named `~/.restic-password.<number>.<date>~`. Copy that file back to `~/.restic-password`. Then put the old password in the vault too, or the next deploy replaces it again:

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
