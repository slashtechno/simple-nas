# Recover

| What was lost | Go to |
|---|---|
| A file or a folder | [1. Restore files or a folder](#1-restore-files-or-a-folder) |
| An app's database (Immich, Gitea, Garage, an app of your own) | [2. Restore an app's database](#2-restore-an-apps-database) |
| A whole drive | [3. Replace a lost drive](#3-replace-a-lost-drive) |
| A whole host, or you are moving it to new hardware | [4. Rebuild or move a host](#4-rebuild-or-move-a-host) |
| The local backup too | [5. Restore from the cloud or an offline copy](#5-restore-from-the-cloud-or-an-offline-copy) |
| Your laptop or the vault password | [6. Replace a lost laptop or vault password](#6-replace-a-lost-laptop-or-vault-password) |
| An encrypted folder's `gocryptfs.conf`, passphrase or key | [encryption.md](./encryption.md#recover-a-lost-gocryptfsconf) |

What the backups hold, and what they leave out: [backups.md](./backups.md#choose-what-is-backed-up).

## Before you start

Restores run on the host. SSH in as the Ansible user (not root) and set this alias once per session:

```bash
alias rp='resticprofile -c /opt/stacks/scripts/profiles.yaml'
```

`rp local.<command>` runs a restic command on the local repository, `rp cloud.<command>` on the cloud one.

The Ansible user cannot write into root-owned folders such as Immich's photos. Restore those as root, with the long form (an alias does not survive `sudo`):

```bash
# local.restore: or cloud.restore. --no-cache: keep root out of the Ansible user's restic cache
# --include: only this path. --target /: back to the original place
sudo resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include <path> --target /
```

- With encrypted folders, run `just unlock pinas` first: a locked folder refuses writes.
- `--include` is a pattern, and resticprofile passes it through a shell unquoted: a path with a space, `[ ]`, `*` or `?` restores nothing or the wrong file. For such a path run restic itself, which takes the pattern as written; in the pattern, `?` stands for each `[` and `]`:

  ```bash
  sudo grep -E 'repository|password-file' /opt/stacks/scripts/profiles.yaml   # the two values below
  sudo restic -r <repository> --password-file <password-file> restore <snapshot-id> --include '/mnt/primary/My Files ?2024?/a.txt' --target /   # My Files [2024]/a.txt
  ```

- A restore of many gigabytes takes hours. Run it in a transient unit, so it goes on when SSH drops or the laptop sleeps. Use the long form, not `rp`:

  ```bash
  # --unit=restore: a name to follow it by; --collect: forget the unit when it ends, even if it failed
  sudo systemd-run --unit=restore --collect resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include <path> --target /
  journalctl -fu restore   # -f: follow its output
  ```

- The paths below use `/mnt/fast`, `/mnt/primary` and `/mnt/backup`; yours are the `mount` values in `drives`. Put a scratch folder on a data drive: `/tmp` can be a RAM disk.

## 1. Restore files or a folder

1. Find the snapshot. `latest` is the newest; a file deleted before the last backup is in an older one.

   ```bash
   rp local.snapshots               # every snapshot and its ID
   rp local.find '<file name>'      # the snapshots that hold a matching file
   ```

2. Restore into a scratch folder to look first, or straight back, which replaces the current files.

   ```bash
   rp local.restore latest --include /mnt/primary/shared/files --target /mnt/primary/restore-scratch
   rp local.restore latest --include /mnt/primary/shared/files --target /
   ```

To copy a file to another machine, download it from the [backups page](./backups.md#add-the-backups-page). Without the page, run this on the other machine:

```bash
# local.dump: print one file, or a folder as a tar archive, from the snapshot (--archive zip: a zip instead); > saves it on this machine
ssh pinas 'resticprofile -c /opt/stacks/scripts/profiles.yaml local.dump latest /mnt/primary/shared/files' > files.tar
```

Unpacked onto exFAT or FAT32, the files lose their owners, permissions and symlinks.

## 2. Restore an app's database

The dumps are in `/mnt/backup/stack-dumps` (`stack_dumps_dir`), the last three of each app. For an older one, restore that folder from a snapshot as in section 1.

### Immich

The dump replays into the database Postgres creates on first start, so it also works on a fresh container.

```bash
ls -lh /mnt/backup/stack-dumps/immich-db-*.sql.gz        # pick a dump
/opt/stacks/scripts/restore-stacks.sh immich /mnt/backup/stack-dumps/immich-db-<timestamp>.sql.gz   # stops and starts Immich itself
```

### Gitea

The restore replaces Gitea's data and repositories: copy whatever was pushed since the dump first. If it fails, Gitea stays stopped.

```bash
ls -lh /mnt/backup/stack-dumps/gitea-dump-*.zip
/opt/stacks/scripts/restore-stacks.sh gitea /mnt/backup/stack-dumps/gitea-dump-<timestamp>.zip   # stops and starts Gitea itself
```

### Garage

Garage's metadata is backed up only as the `garage-meta-*.tar.gz` dump, which holds the node key: keep it as private as the vault. The data blocks are plain files, restored as in section 1. A deploy stops while the blocks folder has files and the metadata folder is empty, so restore the metadata first.

```bash
docker stop garage
mkdir -p /mnt/fast/garage-restore
tar -xzf /mnt/backup/stack-dumps/garage-meta-<timestamp>.tar.gz -C /mnt/fast/garage-restore   # -x: unpack; -z: gzip; -f: this file; -C: into this folder
META=/mnt/fast/appdata/garage/meta                     # the metadata folder in garage's compose.yml
sudo mv $META/db.lmdb $META/db.lmdb.old                # keep the broken one until the restore checks out
sudo mkdir $META/db.lmdb
sudo cp /mnt/fast/garage-restore/snapshots/<newest>/db.lmdb $META/db.lmdb/data.mdb   # the newest snapshot is one LMDB file
sudo cp /mnt/fast/garage-restore/{node_key,node_key.pub,cluster_layout} $META/
docker start garage
```

Delete `db.lmdb.old` and the scratch folder once buckets and keys show up in the web UI.

### An app of your own

For a Postgres dump made by [the `dump.sh` in extending.md](./extending.md#dump-a-database). `myapp` is the app's container, `myapp_db` its database's; the last two words of the `psql` line are `DB_USER` and `DB_NAME` from `dump.sh`.

```bash
ls -lh /mnt/backup/stack-dumps/myapp-db-*.sql.gz   # pick a dump
docker stop myapp                                  # the app must not write meanwhile; stop every container that uses the database
docker start myapp_db
# gunzip -c: unpack to the pipe; -i: psql reads the pipe
# ON_ERROR_STOP and --single-transaction: a restore that fails changes nothing
gunzip -c /mnt/backup/stack-dumps/myapp-db-<timestamp>.sql.gz | docker exec -i myapp_db psql -v ON_ERROR_STOP=1 --single-transaction --username=myapp myapp
docker start myapp                                 # once the line above ended without an error
```

It works on a fresh, empty database too.

## 3. Replace a lost drive

A lost backup drive: [prepare a new one](./drives.md#prepare-a-drive), put its `uuid` in `drives`, deploy, and [run the first backup](./backups.md#switch-backups-on).

A lost data drive:

1. On the host, stop the backup timers, so no run saves the empty drive.

   ```bash
   sudo systemctl stop backup-local.timer backup-cloud.timer backup-check.timer   # a deploy that includes the backup role starts them
   ```

2. [Prepare the new drive](./drives.md#prepare-a-drive), put its `uuid` in the old drive's `drives` entry, and mount it.

   ```bash
   just deploy storage --limit pinas
   ```

3. With encrypted folders on the drive, [set each up again](./encryption.md#set-up-a-folder) (a new key: save it) and unlock.
4. Restore the drive from the newest snapshot that held it (`rp local.snapshots`). The restore also writes back each encrypted folder's old `gocryptfs.conf`, which cannot open files written under step 3's new key, so set the new ones aside and put them back after.

   ```bash
   sudo cp /mnt/primary/.<name>.gocryptfs/gocryptfs.conf /root/<name>.gocryptfs.conf   # each encrypted folder: the conf step 3 made
   sudo resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include /mnt/primary --target /
   sudo cp /root/<name>.gocryptfs.conf /mnt/primary/.<name>.gocryptfs/gocryptfs.conf   # each encrypted folder: the new conf back
   ```

5. Start everything, then restore the databases the backup holds only as dumps (section 2).

   ```bash
   just deploy '' --limit pinas -e docker_recreate=always   # every role and stack; recreate unchanged containers too
   ```

## 4. Rebuild or move a host

You need the vault password and `config/` ([section 6](#6-replace-a-lost-laptop-or-vault-password) without them). A rebuilt host keeps its name and its files in `config/`.

For a move, add the new host to `config/inventory.yml` under a new name and copy the whole `config/host_vars/<old>/` folder, `vault.yml` included. Do not run `just setup` for it: its new database passwords would not match the data you restore.

1. Install the OS and bring the host up as far as SSH, and the tailnet if it uses Tailscale ([setup.md](./setup.md)).
2. Plug in the data drives that survived, one at a time so you can tell them apart. [Prepare](./drives.md#prepare-a-drive) new ones for the rest and put their `uuid` values in `drives`.
3. Deploy, and run `just unlock pinas` if you use encrypted folders (on new drives, [set them up](./encryption.md#set-up-a-folder) first). Stacks whose drive is new start empty.

   ```bash
   just deploy '' --limit pinas
   ```

4. For each new data drive, restore it: from the backup drive as in section 3, steps 1 and 4, or from the cloud as in section 5.
5. Restore the databases (section 2).
6. Deploy again, so the rendered files match `config/`.
7. After a move, move the public names last: a hostname may be in only one host's `cloudflared_ingress`. Take it out of the old host and deploy both. Then retire the old host ([deploy.md](./deploy.md)).

## 5. Restore from the cloud or an offline copy

1. Stop the weekly job, so its next run does not make the empty host the newest snapshot.

   ```bash
   sudo systemctl stop backup-cloud.timer   # a deploy that includes the backup role starts it
   ```

2. Restore the newest snapshot.

   ```bash
   # latest: the newest snapshot, or an ID from `rp cloud.snapshots`
   sudo resticprofile -c /opt/stacks/scripts/profiles.yaml cloud.restore latest --no-cache --target /
   sudo chown "$USER:" ~/.config/rclone/rclone.conf   # rclone saves a refreshed login as root under sudo; the weekly job runs as you
   ```

3. Restore the databases from the restored dumps (section 2). Garage's metadata is useful only with its data blocks.

What the cloud does not hold comes back only from an [offline copy](./backups.md#keep-an-offline-copy):

```bash
# -r: the copy's repository. ~ is your home, where the deploy writes the password file. latest: or an ID from `snapshots`
sudo restic -r /mnt/offline/restic-repo --password-file ~/.restic-password --no-cache restore latest --target /
```

## 6. Replace a lost laptop or vault password

A lost laptop: clone `config/` from its [git repository](./config.md#keep-config-in-git) and follow [a second laptop](./config.md#set-up-a-second-laptop) with the vault password from your password manager.

A lost vault password: no vault file opens again. A deployed host still has the values in plain files: the restic password in `~/.restic-password`, and each stack's secrets in `/opt/stacks/<stack>/.env`. Copy the restic password to your password manager first, then write new vault files with those values ([config.md](./config.md)) under a new vault password.
