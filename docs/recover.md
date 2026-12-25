# Recover

How to get lost data back from the [backups](./backups.md).

| What was lost | Go to |
|---|---|
| A file or a folder | [1. Restore files or a folder](#1-restore-files-or-a-folder) |
| An app's database | [2. Restore an app's database](#2-restore-an-apps-database) |
| A whole drive | [3. Replace a lost drive](#3-replace-a-lost-drive) |
| A whole server, or you are moving to new hardware | [4. Rebuild or move a host](#4-rebuild-or-move-a-host) |
| The local backup too | [5. Restore from the cloud or an offline copy](#5-restore-from-the-cloud-or-an-offline-copy) |
| Your laptop or the vault password | [6. Replace a lost laptop or vault password](#6-replace-a-lost-laptop-or-vault-password) |
| The `gocryptfs.conf`, passphrase or key of an encrypted folder | [encryption.md](./encryption.md#recover-a-lost-gocryptfsconf) |

## Before you start

Restores run on the server. Connect with SSH as the Ansible user and set this short name, which lasts until you log out:

```bash
alias rp='resticprofile -c /opt/stacks/scripts/profiles.yaml'
```

`rp local.<command>` then runs a restic command on the local backup, and `rp cloud.<command>` on the cloud one.

If you use encrypted folders, run `just unlock pinas` on your laptop first. Nothing can be written to a locked folder.

The examples use `/mnt/fast`, `/mnt/primary` and `/mnt/backup`. Yours are the `mount` values in `drives`. If you [moved the dumps and the backup logins](./encryption.md#lock-the-dumps-and-backup-logins) into an encrypted folder, use those paths in place of `/mnt/backup/stack-dumps` and `~/.restic-password`.

### Restore files that belong to root

`rp` can't write files that belong to root, such as Immich's photos. `rp local.ls -l latest <path>` shows who owns the files. For root's, use `sudo` with the full command:

```bash
# --no-cache: keep root's files out of your restic cache
# --include: only this path. --target /: put it back where it was
sudo resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include <path> --target /
```

### Restore many gigabytes

This can take hours. Let systemd run it, so that it goes on if your connection drops. For example:

```bash
# --unit: a name for it; --collect: forget it when it ends, also after an error
sudo systemd-run --unit=restore --collect resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include <path> --target /
journalctl -fu restore   # restore: the name given with --unit
```

### Restore a path with spaces or special characters

With a space, `[`, `]`, `*` or `?` in the path, `resticprofile` can restore nothing or the wrong file. Run `restic` itself, and write `?` in place of each `[` and `]`:

```bash
grep -E 'repository|password-file' /opt/stacks/scripts/profiles.yaml   # the two values to fill in below
sudo restic -r <repository> --password-file <password-file> restore <snapshot-id> --no-cache --include '/mnt/primary/My Files ?2024?/a.txt' --target /   # My Files [2024]/a.txt
```

## 1. Restore files or a folder

1. Find the right snapshot. `latest` is the newest, but a file that you deleted before the last backup is only in an older one.

   ```bash
   rp local.snapshots               # every snapshot and its ID
   rp local.find '<file name>'      # the snapshots that have a matching file
   ```

2. Restore into a separate folder on a data drive, so you can look at the files first.

   ```bash
   rp local.restore latest --include /mnt/primary/shared/files --target /mnt/primary/restore-scratch
   ```

   The files are then in `/mnt/primary/restore-scratch/mnt/primary/shared/files`, because restic keeps the full path. Move what you need, then delete `restore-scratch`, or the next backup includes it.

   Or restore straight back to where the files were. **This replaces the current files.**

   ```bash
   rp local.restore latest --include /mnt/primary/shared/files --target /
   ```

To get files onto another computer, download them from the [backups page](./backups.md#add-the-backups-page). Without that page, run this on the other computer:

```bash
# local.dump: send a folder as a tar archive, or a single file as it is
ssh <user>@<server's address> 'resticprofile -c /opt/stacks/scripts/profiles.yaml local.dump latest /mnt/primary/shared/files' > files.tar
```

## 2. Restore an app's database

The last three dumps of each app are in `/mnt/backup/stack-dumps`, or in `/var/lib/backup-work/stack-dumps` if the server has only the cloud backup. For an older dump, restore that folder from an older snapshot, as in section 1.

### Immich

This stops Immich, replaces its database and starts it again.

```bash
ls -lh /mnt/backup/stack-dumps/immich-db-*.sql.gz        # choose a dump
/opt/stacks/scripts/restore-stacks.sh immich /mnt/backup/stack-dumps/immich-db-<timestamp>.sql.gz
```

### Gitea

This replaces Gitea's database, settings and repositories. **Anything pushed since the dump is lost**, so copy it somewhere first.

```bash
ls -lh /mnt/backup/stack-dumps/gitea-dump-*.zip
/opt/stacks/scripts/restore-stacks.sh gitea /mnt/backup/stack-dumps/gitea-dump-<timestamp>.zip
```

If either restore fails, the app stays stopped. Fix the error it shows and run the command again.

### Garage

Garage has data blocks, which are ordinary files that you restore as in section 1, and metadata, which says what the blocks belong to. The metadata is in the dump `garage-meta-*.tar.gz`, together with Garage's private key, so don't share that file.

On a new drive the metadata folder is empty, and a deploy of Garage stops until you have done this. Leave out the lines with `docker` and `mv` then, and deploy at the end.

```bash
docker stop garage
mkdir -p /mnt/fast/garage-restore
tar -xzf /mnt/backup/stack-dumps/garage-meta-<timestamp>.tar.gz -C /mnt/fast/garage-restore   # -x: unpack; -z: gzip; -f: this file; -C: into this folder
META=/mnt/fast/appdata/garage/meta                     # the metadata folder in Garage's compose.yml
sudo mv $META/db.lmdb $META/db.lmdb.old                # keep the current one until you know the restore worked
sudo mkdir -p $META/db.lmdb
sudo cp /mnt/fast/garage-restore/snapshots/<newest>/db.lmdb $META/db.lmdb/data.mdb   # the snapshot is a single file
sudo cp /mnt/fast/garage-restore/{node_key,node_key.pub,cluster_layout} $META/
docker start garage
```

When you can see your buckets and keys in Garage's web page, delete `db.lmdb.old` and `/mnt/fast/garage-restore`.

### An app of your own

This is for a Postgres database with [the `dump.sh` from extending.md](./extending.md#dump-a-database). `--username` and the last word of the `psql` line are `DB_USER` and `DB_NAME` from that file.

```bash
ls -lh /mnt/backup/stack-dumps/myapp-db-*.sql.gz   # choose a dump
docker stop myapp                                  # every container that uses the database
docker start myapp_db
# gunzip -c: unpack into the pipe; -i: let psql read from the pipe
# ON_ERROR_STOP and --single-transaction: if anything fails, nothing is changed
gunzip -c /mnt/backup/stack-dumps/myapp-db-<timestamp>.sql.gz | docker exec -i myapp_db psql -v ON_ERROR_STOP=1 --single-transaction --username=myapp myapp
docker start myapp                                 # when the line above has ended without an error
```

## 3. Replace a lost drive

If you lost the **backup drive**, [detach it](./drives.md#detach-a-drive) (steps 1 to 3), [prepare a new one](./drives.md#prepare-a-drive), put its `uuid` in `drives`, deploy everything, and [run the first backup](./backups.md#switch-backups-on).

If you lost a **data drive**:

1. Stop the backup timers on the server, so that no backup saves the empty drive.

   ```bash
   sudo systemctl stop backup-local.timer backup-cloud.timer backup-check.timer   # the deploy in step 6 starts them again
   ```

2. [Detach the old drive](./drives.md#detach-a-drive) (steps 1 to 3), which also stops the apps that use it.
3. [Prepare the new drive](./drives.md#prepare-a-drive). Replace the `uuid` in the old drive's entry in `drives`, and mount it:

   ```bash
   just deploy storage --limit pinas
   ```

4. If the drive had encrypted folders, [set each one up again](./encryption.md#set-up-a-folder) and save its new key. Start at step 2 there: the path is already in `encrypted_folders`, and the deploy in step 1 would start the backup timers again. Then set aside each new `gocryptfs.conf`, because the restore replaces it with the old one, which can't open files written with the new key.

   ```bash
   sudo cp /mnt/primary/.<name>.gocryptfs/gocryptfs.conf /root/<name>.gocryptfs.conf
   ```

5. Restore the drive from the newest snapshot that still has its files (`rp local.snapshots` lists them):

   ```bash
   sudo resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include /mnt/primary --target /
   ```

   For each encrypted folder, put the new `gocryptfs.conf` back:

   ```bash
   sudo cp /root/<name>.gocryptfs.conf /mnt/primary/.<name>.gocryptfs/gocryptfs.conf
   ```

6. If the server runs Garage and its metadata was on this drive, [restore that](#garage) now. Then start everything:

   ```bash
   just deploy '' --limit pinas -e docker_recreate=always   # also recreate containers whose settings did not change
   ```

7. Restore the other databases that were on the drive, as in section 2.

## 4. Rebuild or move a host

You need `config/` and the vault password. If you lost those, start with [section 6](#6-replace-a-lost-laptop-or-vault-password).

A server that you **rebuild** keeps its name and its files in `config/`. To **move** to a new one, add it to `config/inventory.yml` under a new name, and copy the whole folder `config/host_vars/<old>/`, including `vault.yml`. Don't run `just setup` for it, because the new database passwords would not match your data.

1. Install the OS, and Tailscale if you use it ([setup.md](./setup.md)).
2. Plug in the data drives that survived, one at a time so you can tell them apart. [Prepare](./drives.md#prepare-a-drive) new drives for the rest, and put their `uuid` values in `drives`.
3. Deploy, and run `just unlock pinas` if you use encrypted folders. If their drive is new, [set them up](./encryption.md#set-up-a-folder) first.

   ```bash
   just deploy '' --limit pinas
   ```

   Apps whose drive is new start empty.
4. For each new data drive, stop the apps that use it (`docker compose down` in their folders under `/opt/stacks`), then restore it:
   - **If you have the backup drive,** stop the backup timers (step 1 of section 3). For each encrypted folder, copy its new `gocryptfs.conf` aside with the command in step 4 there. Then restore the drive as in step 5.
   - **If you don't,** follow section 5.
5. Restore [Garage's metadata](#garage) if you use Garage, and deploy again as in step 3.
6. Restore the other databases, as in section 2.
7. If you moved, change the public web names last, because a name can be in the `cloudflared_ingress` of only one server. Take it out of the old server's list, deploy both servers, and [retire the old one](./deploy.md#retire-a-host).

## 5. Restore from the cloud or an offline copy

If you set up encrypted folders again, first set aside each new `gocryptfs.conf`, and put it back after the restore, as in steps 4 and 5 of section 3.

1. Stop the weekly backup, so that it does not save the empty server.

   ```bash
   sudo systemctl stop backup-cloud.timer   # the deploy in step 3 starts it again
   ```

2. Restore the newest snapshot, or an ID from `rp cloud.snapshots`.

   ```bash
   sudo resticprofile -c /opt/stacks/scripts/profiles.yaml cloud.restore latest --no-cache --target /
   sudo chown "$USER:" ~/.config/rclone/rclone.conf   # Google Drive only: rclone may have saved it as root, and the weekly backup runs as you
   ```

3. Deploy everything, so that the files in `/opt/stacks` match `config/` again.

   ```bash
   just deploy '' --limit pinas
   ```

4. Restore the databases from the dumps, as in section 2.

The cloud backup has [only part of your data](./backups.md#choose-what-is-backed-up) unless you added more. The rest can only come from an [offline copy](./backups.md#keep-an-offline-copy):

```bash
# -r: the repository on the offline drive; the password file is written by the deploy
sudo restic -r /mnt/offline/restic-repo --password-file ~/.restic-password --no-cache restore latest --target /
```

## 6. Replace a lost laptop or vault password

**If you lost the laptop**, get `config/` from its [git repository](./config.md#keep-config-in-git) and [set up a second laptop](./config.md#set-up-a-second-laptop), with the vault password from your password manager.

**If you lost the vault password**, the vault files can't be opened again. A running server still has most of the secrets in plain files:

1. Copy the restic password from `~/.restic-password` to your password manager. You need it for every restore.
2. Collect each app's secrets from `/opt/stacks/<app>/.env`.
3. Choose a new vault password and write new vault files with those values ([config.md](./config.md)).
