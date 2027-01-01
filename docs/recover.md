# Recover

How to get lost data back from the [backups](./backups.md). Find your case, read [Before you start](#before-you-start), then follow that one section from its first step.

| What was lost | Go to |
|---|---|
| A file or a folder | [1. Restore files or a folder](#1-restore-files-or-a-folder) |
| A whole app, with its files and database | [A whole app](#a-whole-app) |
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

Each run of the backup saved a snapshot: all the files as they were at that moment. A restore writes the files of one snapshot back. It replaces files that have the same name, and leaves other files alone. If it ends with `Restored 0 files/dirs`, the path you gave is not in that snapshot, so check how it is written.

If you use encrypted folders, run `just unlock pinas` on your laptop first. Nothing can be written to a locked folder.

The examples use `/mnt/fast`, `/mnt/primary` and `/mnt/backup`. Yours are the `mount` values in `drives`. If you [moved the dumps and the backup logins](./encryption.md#lock-the-dumps-and-backup-logins) into an encrypted folder, use those paths in place of `/mnt/backup/stack-dumps` and `~/.restic-password`.

### Restore files that belong to root

Files that you restore with `rp` belong to you afterwards, and `rp` can't write into a folder that belongs to root, such as Immich's photos. `rp local.ls -l latest <path>` shows who owns the files. If that is anyone else than you, use `sudo` with the full command, which also gives the files back to their owner:

```bash
# --no-cache: keep root's files out of your restic cache
# --include: only this path. --target /: put it back where it was
sudo resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include <path> --target /
```

### Restore many gigabytes

This can take hours. Let systemd run it, so that it goes on if your connection drops:

```bash
# --unit: a name for it; --collect: forget it when it ends, also after an error
sudo systemd-run --unit=restore --collect resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include <path> --target /
journalctl -fu restore   # follow it; Ctrl-C stops following, not the restore
```

It is done when the log says `restore.service: Deactivated successfully`. If it says `Failed with result`, the lines above that name the files it could not restore. You can run the same command again.

## 1. Restore files or a folder

1. Find the right snapshot. `latest` is the newest, but a file that you deleted before the last backup is only in an older one.

   ```bash
   rp local.snapshots               # every snapshot and its ID
   rp local.find '<file name>'      # the snapshots that have a matching file
   ```

2. Restore into a separate folder on a data drive, so you can look at the files first.

   ```bash
   rp local.restore <snapshot-id> --include /mnt/primary/shared/files --target /mnt/primary/restore-scratch
   ```

   The files are then in `/mnt/primary/restore-scratch/mnt/primary/shared/files`, because restic keeps the full path. Move what you need, then delete `restore-scratch`, or the next backup includes it.

   Or restore straight back to where the files were. **This replaces the current files.** If an app uses them, stop it first with `docker compose down` in its folder under `/opt/stacks`, and start it again afterwards with `docker compose up -d`.

   ```bash
   rp local.restore <snapshot-id> --include /mnt/primary/shared/files --target /
   ```

   If the files [belong to root](#restore-files-that-belong-to-root), or the path has [special characters](#restore-a-path-with-spaces-or-special-characters), this command doesn't work. Follow the link that fits.

To get files onto another computer, download them from the [backups page](./backups.md#add-the-backups-page). Without that page, run this on the other computer:

```bash
# local.dump: send a folder as a tar archive, or a single file as it is
ssh <user>@<server's address> 'resticprofile -c /opt/stacks/scripts/profiles.yaml local.dump latest /mnt/primary/shared/files' > files.tar
```

### Restore a path with spaces or special characters

With a space, `[`, `]`, `*` or `?` in the path, `resticprofile` can restore nothing or the wrong file. Run `restic` itself, put the path in single quotes, and write a `\` before each `[`, `]`, `*` and `?`:

```bash
grep -E 'repository|password-file' /opt/stacks/scripts/profiles.yaml   # the two values to fill in below
sudo restic -r <repository> --password-file <password-file> restore <snapshot-id> --no-cache --include '/mnt/primary/My Files \[2024\]/a.txt' --target /   # My Files [2024]/a.txt
```

For a cloud backup on Google Drive, `restic` also needs the login. Write `sudo RCLONE_CONFIG="$HOME/.config/rclone/rclone.conf" restic` in place of `sudo restic`.

### A whole app

Use this when an app's files and its database are both lost or damaged. Take both from the same snapshot, because the database refers to the files.

1. Stop the app on the server: `docker compose down` in its folder under `/opt/stacks`.
2. Pick a snapshot with `rp local.snapshots`, and restore the app's folders from it to where they were, as the steps above show. They are under `volumes:` in the app's `compose.yml`. Most belong to root or another user, so use the [command with `sudo`](#restore-files-that-belong-to-root).

   **Don't restore the folder of a Postgres, MySQL or MariaDB database**, such as `appdata/myapp/postgres`. Its contents come from the dump. If that folder is damaged or you are not sure, move it aside, so that the database starts empty in step 4:

   ```bash
   sudo mv /mnt/fast/appdata/myapp/postgres /mnt/fast/appdata/myapp/postgres.old   # delete it when the app works
   ```
3. Get the dump from that snapshot too, into a separate folder. If the server has only the cloud backup, write `/var/lib/backup-work/stack-dumps` in place of `/mnt/backup/stack-dumps`:

   ```bash
   rp local.restore <snapshot-id> --include /mnt/backup/stack-dumps --target /mnt/primary/restore-scratch
   ls -lh /mnt/primary/restore-scratch/mnt/backup/stack-dumps/<app>
   ```

4. For Garage, don't start it yet: follow [its own steps](#garage) with the dump from that folder, without the two `docker` commands, and run `docker compose up -d` at the end. For any other app, start it with `docker compose up -d`, and [restore its database](#2-restore-an-apps-database) from the newest dump of the app in that folder. An app without a dump is done after the start.
5. When the app works, delete `/mnt/primary/restore-scratch`, or the next backup includes it.

If the app's dump is a copy of its whole data folder (`myapp-data-*.tar.gz`, or Gitea's `gitea-dump-*.zip`), don't restore that folder in step 2, because the dump has its files too. Still restore the app's other folders.

## 2. Restore an app's database

The last three dumps of each app are in `/mnt/backup/stack-dumps/<app>`, or in `/var/lib/backup-work/stack-dumps/<app>` if the server has only the cloud backup. The app must have been deployed, because the restore uses its containers. Its database may be new and empty.

If you need an older dump, get it from an older snapshot: [restore the `stack-dumps` folder into a separate folder](#1-restore-files-or-a-folder). Don't put an old dump back in `stack-dumps/<app>`, because the next backup deletes all but the newest three there. In some older snapshots the dumps of all apps are directly in `stack-dumps`.

### Immich

This stops Immich, replaces its database and starts it again.

```bash
ls -lh /mnt/backup/stack-dumps/immich/immich-db-*.sql.gz        # choose a dump
/opt/stacks/immich/restore.sh /mnt/backup/stack-dumps/immich/immich-db-<timestamp>.sql.gz
```

### Gitea

This replaces Gitea's database, settings and repositories. **Anything pushed since the dump is lost**, so copy it somewhere first.

```bash
ls -lh /mnt/backup/stack-dumps/gitea/gitea-dump-*.zip
/opt/stacks/gitea/restore.sh /mnt/backup/stack-dumps/gitea/gitea-dump-<timestamp>.zip
```

If either restore fails, the app stays stopped. Fix the error it shows and run the command again.

### Garage

Garage keeps two things. The data blocks are ordinary files, in `/mnt/primary/appdata/garage/data`, so [restore that folder](#1-restore-files-or-a-folder) if it is lost. The metadata says which file each block belongs to, and is in the dump `garage-meta-*.tar.gz`. That file also has Garage's private key, so don't share it.

On a new drive the metadata folder is empty, and a deploy of Garage stops until you have restored it. There is no container to stop and no old metadata to keep then, so skip the two `docker` commands and the `mv` command below, and deploy Garage at the end.

```bash
docker stop garage
mkdir -p /mnt/fast/garage-restore
tar -xzf /mnt/backup/stack-dumps/garage/garage-meta-<timestamp>.tar.gz -C /mnt/fast/garage-restore   # -x: unpack; -z: gzip; -f: this file; -C: into this folder
META=/mnt/fast/appdata/garage/meta                     # the metadata folder in Garage's compose.yml
sudo mv $META/db.lmdb $META/db.lmdb.old                # keep the current one until you know the restore worked
sudo mkdir -p $META/db.lmdb
sudo cp /mnt/fast/garage-restore/snapshots/<newest>/db.lmdb $META/db.lmdb/data.mdb   # the snapshot is a single file
sudo cp /mnt/fast/garage-restore/{node_key,node_key.pub,cluster_layout} $META/
docker start garage
```

When you can see your buckets and keys in Garage's web page, delete `db.lmdb.old` and `/mnt/fast/garage-restore`. If they are not there, run `docker stop garage`, delete the new `db.lmdb`, rename `db.lmdb.old` back to `db.lmdb`, and try again with an older dump.

### An app of your own

These are for an app with one of [the two `dump.sh` scripts from backups.md](./backups.md#dump-a-database).

**A Postgres database.** `--username` and the last word of the `psql` line are `DB_USER` and `DB_NAME` from that file.

```bash
ls -lh /mnt/backup/stack-dumps/myapp/myapp-db-*.sql.gz   # choose a dump
docker stop myapp                                  # every container that uses the database
docker start myapp_db
# gunzip -c: unpack into the pipe; -i: let psql read from the pipe
# ON_ERROR_STOP and --single-transaction: if anything fails, nothing is changed
gunzip -c /mnt/backup/stack-dumps/myapp/myapp-db-<timestamp>.sql.gz | docker exec -i myapp_db psql -v ON_ERROR_STOP=1 --single-transaction --username=myapp myapp
docker start myapp                                 # when the line above has ended without an error
```

If `psql` can't connect, the database is still starting. Wait a few seconds and run the `gunzip` command again.

**A copy of the app's data folder**, `myapp-data-*.tar.gz`. This replaces the whole folder:

```bash
ls -lh /mnt/backup/stack-dumps/myapp/myapp-data-*.tar.gz   # choose a dump
DATA=/mnt/fast/appdata/myapp                         # the folder on the server, from the app's compose.yml
docker stop myapp
sudo mv $DATA $DATA.old                              # keep the current one until you know the restore worked
sudo mkdir $DATA
sudo chown --reference=$DATA.old $DATA               # the same owner as before
# -x: unpack; -z: gzip; -f: this file; -C: into this folder; --strip-components=1: without the top folder in the dump
sudo tar -xzf /mnt/backup/stack-dumps/myapp/myapp-data-<timestamp>.tar.gz -C $DATA --strip-components=1
docker start myapp
```

When the app has its data again, delete `/mnt/fast/appdata/myapp.old`.

## 3. Replace a lost drive

If you lost the **backup drive**, [detach it](./drives.md#detach-a-drive) (steps 1 to 3), [prepare a new one](./drives.md#prepare-a-drive), put its `uuid` in `drives`, deploy everything, and [run the first backup](./backups.md#switch-backups-on). The old snapshots are gone.

If you lost a **data drive**, follow these steps. The example is `/mnt/primary`. If the local backup is lost too, or you never had one, do steps 1 to 4 and then go on with [section 5](#5-restore-from-the-cloud-or-an-offline-copy).

1. Stop the backups on the server, so that none of them saves the empty drive.

   ```bash
   sudo systemctl stop backup-local.timer backup-cloud.timer backup-check.timer   # a timer that is "not loaded" is fine
   sudo rm -f /opt/stacks/scripts/after-unlock.d/50-backups.sh                    # it starts a backup after an unlock
   ```

   When you deploy everything in step 6, the timers start again and the deleted script is put back. If the server restarts before the deploy that starts the apps, stop them again: a missed backup starts at boot.

2. [Detach the old drive](./drives.md#detach-a-drive) (steps 1 to 3), which also stops the apps that use it.
3. [Prepare the new drive](./drives.md#prepare-a-drive). Replace the `uuid` in the old drive's entry in `drives`, and the `fstype` if you chose another one. Keep the same `mount`. Then mount it:

   ```bash
   just deploy storage --limit pinas   # only storage: anything more could start the backups or the apps too early
   ```

4. If the drive had encrypted folders, create each one again. The path is already in `encrypted_folders`, so this is all on the server:

   ```bash
   sudo mkdir -p /mnt/primary/<name>
   sudo /opt/stacks/scripts/setup-encrypted-folder.sh /mnt/primary/<name>   # asks for a passphrase and prints a new master key
   sudo cp /mnt/primary/.<name>.gocryptfs/gocryptfs.conf /root/primary-<name>.gocryptfs.conf
   ```

   Use the passphrase of your other folders, and save the new master key in your password manager. The last line saves the new `gocryptfs.conf` in `/root`. Its name starts with the drive's name, because folders on two drives can have the same name. **For a folder on another drive, change `primary` everywhere in these commands,** or one file replaces the other. You need the copy because the restore in the next step replaces the new file with the old one, which can't open files written with the new key.

   If you had [moved the backup logins](./encryption.md#lock-the-dumps-and-backup-logins) into a folder on this drive, run `just deploy backup --limit pinas` now to write them again, and then repeat step 1.

5. Restore the drive. `rp local.snapshots` lists the snapshots. Take the newest one from before the drive was lost. This can take hours, and goes on if your connection drops.

   ```bash
   sudo systemd-run --unit=restore --collect resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include /mnt/primary --target /
   journalctl -fu restore   # wait for "Deactivated successfully"
   ```

   Then, for each encrypted folder, put the new `gocryptfs.conf` back. **If you skip this, the folder can't be opened after the next reboot.**

   ```bash
   sudo cp /root/primary-<name>.gocryptfs.conf /mnt/primary/.<name>.gocryptfs/gocryptfs.conf   # for each folder; change primary, in both places, for one on another drive
   ```

6. If the server runs Garage and its metadata was on this drive, [restore Garage's metadata](#garage) now. Then start everything:

   ```bash
   just deploy '' --limit pinas -e docker_recreate=always   # also recreate containers whose settings did not change
   ```

   If the deploy stops at Immich because `system-config answered 401`, its database is still empty and doesn't know the deploy's key. Restore that database (step 7) and run the deploy again.

7. Restore the other databases that were on the drive. [Section 2](#2-restore-an-apps-database) has the commands for each app. **Do this on the same day.** Until then each backup adds a dump of the empty databases, and only the newest three dumps are kept.
8. If stacks that you made in Dockge were on the drive, start them again on Dockge's page. The deploy doesn't do that.
9. Reboot the server once, and run `just unlock pinas` if you use encrypted folders. Until that reboot, apps can write to the root drive when the new drive is missing.

## 4. Rebuild or move a host

You need `config/` and the vault password. If you lost those, start with [section 6](#6-replace-a-lost-laptop-or-vault-password).

If you need some files before the server works again and its drives survived, connect a drive to another Linux computer and copy them. For an encrypted folder, [open it there](./encryption.md#open-a-folder-on-another-computer).

If you **rebuild** a server, for example because its root drive failed, or move to new hardware when the old server no longer works, keep the server's name and its files in `config/`, and go straight to [Rebuild the server](#rebuild-the-server).

### Before you move to a new server

If the old server still works, do this first. Its apps are down from step 4 until the new server is ready.

1. Make a last backup on the old server, which also exports the databases.

   ```bash
   sudo systemctl start backup-local   # returns when it is done
   sudo systemctl start backup-cloud   # only if you use the cloud backup
   ```

2. Add the new server to `config/inventory.yml` under a new name, and copy the old one's settings and secrets. Don't run `just setup` for it, because its new database passwords would not match your data.

   ```bash
   cp -r config/host_vars/pinas config/host_vars/newnas   # -r: the whole folder, vault.yml included
   grep -rn pinas config --include='*.yml'                # other places that name the old server; it can't look inside the vaults
   ```

3. Copy each file `config/stacks/<app>/compose.pinas.yml`, if you have any, to `compose.newnas.yml`. Without it, an app could look for its data in the wrong folder.
4. Stop the old server's apps, which also frees its web names for the new server. The data stays on the drives. Change these two settings, then deploy it:

   ```yaml
   # config/host_vars/pinas/vars.yml
   stacks: []
   backup_cloud_enabled: false
   ```

   ```bash
   just deploy '' --limit pinas
   ```

5. Shut the old server down, and move the drives that you want to keep using, with the backup drive. Leave the rest as it is until the new server works.

If something goes wrong and you want the old server back, shut the new one down and take it out of `config/inventory.yml`. Delete the `config/stacks/<app>/compose.newnas.yml` files that you made in step 3, or the deploy stops. Put the drives back in the old one, put back the old values of `stacks` and `backup_cloud_enabled` in its `vars.yml`, and deploy it.

Now follow the steps below for the new server, with its name in place of `pinas`.

### Rebuild the server

1. Install the OS, with SSH and your key ([setup.md](./setup.md#2-install-the-os-on-the-host)). Use the same user name as before. In `config/inventory.yml`, set `ansible_host` to the server's address on your home network. If SSH says that the host's key changed, run `ssh-keygen -R <that address>` on the laptop.
2. Plug in the drives that survived, one at a time so you can tell them apart. [Prepare](./drives.md#prepare-a-drive) new drives for the rest, and put their `uuid` values in `drives`. If you have no drive for the local backup yet, set `backup_local_enabled: false` for now, and take `backups` out of `stacks`.
3. Install the basics and join the tailnet. If you rebuild a server that was on Tailscale, first remove its old entry in the admin console, or it gets another name, such as `pinas-1`. If you don't use Tailscale, run only `just deploy storage,base --limit pinas -K`, and go on with step 4.

   ```bash
   just deploy storage,base,tailscale --limit pinas -K   # -K: ask for the sudo password, on this first run only
   ssh <user>@<LAN address> sudo tailscale up            # open the link it prints
   ```

   Then set `ansible_host` to the tailnet name again, and turn off key expiry for the server in the admin console. If you rebuilt a server under its old name, the laptop still has the old SSH key for that name and refuses to connect until you remove it:

   ```bash
   ssh-keygen -R <the tailnet name>   # on the laptop
   ```

4. If you use encrypted folders, install the scripts. Create the folders that were on a new drive, with the commands in step 4 of [section 3](#3-replace-a-lost-drive), and unlock the ones on drives that survived.

   ```bash
   just deploy encryption --limit pinas
   just unlock pinas                      # after you created the others
   ```

5. Install the backup part without the apps, then stop its timers on the server, so that no backup saves an empty drive.

   ```bash
   just deploy backup --limit pinas                                               # on the laptop
   sudo systemctl stop backup-local.timer backup-cloud.timer backup-check.timer   # on the server; "not loaded" is fine
   ```

   If the server restarts before the deploy that starts the apps, stop them again: a missed backup starts at boot.

6. Restore what was on the drives you lost. If every data drive survived, skip this.
   - **If you have the backup drive,** do step 5 of [section 3](#3-replace-a-lost-drive) for each new data drive.
   - **If you don't,** do steps 2 and 3 of [section 5](#5-restore-from-the-cloud-or-an-offline-copy).

7. If you use Garage and its metadata was on a drive you lost, [restore Garage's metadata](#garage). Then deploy everything, which starts the apps and the backup timers:

   ```bash
   just deploy '' --limit pinas
   ```

   If the deploy stops at Immich because `system-config answered 401`, restore Immich's database (step 8) and run the deploy again.

8. Restore the databases that were on a drive you lost. [Section 2](#2-restore-an-apps-database) has the commands for each app. **Do this on the same day,** because each backup adds a dump of the empty databases and only the newest three are kept.
9. Start the stacks that you made in Dockge, on its page. Compose projects that you made yourself in `/opt/stacks` were on the root drive, so only the cloud backup has them. If you didn't follow section 5, get them back like this:

   ```bash
   rp cloud.restore latest --include /opt/stacks/<name> --target /
   cd /opt/stacks/<name> && docker compose up -d
   ```

10. Reboot the server. On a Raspberry Pi, deploy once more after that, so that the apps' memory limits work.

    ```bash
    ssh <user>@<server's address> sudo reboot
    just unlock pinas                                        # only with encrypted folders
    just deploy '' --limit pinas -e docker_recreate=always   # only on a Raspberry Pi
    ```

11. Open your apps and look at your data. Then run a backup with `sudo systemctl start backup-local` and check it with `just backups pinas`.

If you moved, and everything works, take the old server out: remove it from `config/inventory.yml`, delete its folder in `config/host_vars/` and its `compose.<old name>.yml` files, and remove it in the Tailscale admin console. If it ran `cloudflared`, also delete its empty tunnel in the Cloudflare dashboard, under Zero Trust, Networks, Tunnels.

## 5. Restore from the cloud or an offline copy

Use this when the local backup is lost too. The cloud backup has the database dumps, `/opt/stacks`, Copyparty's settings, and [the folders you added](./backups.md#choose-what-is-backed-up). Everything else can only come from an [offline copy](./backups.md#keep-an-offline-copy).

The new drives must be mounted and the backup part installed. On a new server, do steps 1 to 5 of [Rebuild the server](#rebuild-the-server) first. If only drives were lost, do steps 1 to 4 of [section 3](#3-replace-a-lost-drive), also for the backup drive.

1. Stop the backups, so that none of them saves the empty server.

   ```bash
   sudo systemctl stop backup-local.timer backup-cloud.timer backup-check.timer   # a timer that is "not loaded" is fine
   ```

   If the server restarts before the deploy that starts the apps, stop them again: a missed backup starts at boot.

2. If you have an offline copy, restore it first, because the cloud backup may be newer. Plug the drive in and [mount it](./backups.md#keep-an-offline-copy) at `/mnt/offline`.

   ```bash
   # -r: the repository on the offline drive; the password file is written by the deploy
   sudo systemd-run --unit=restore-offline --collect restic -r /mnt/offline/restic-repo --password-file ~/.restic-password --no-cache restore latest --target /
   journalctl -fu restore-offline   # wait for "Deactivated successfully"
   ```

3. Restore the cloud backup. `latest` is the newest snapshot. If a backup already ran on the empty server, take the ID of an older one from `rp cloud.snapshots`.

   ```bash
   sudo systemd-run --unit=restore-cloud --collect resticprofile -c /opt/stacks/scripts/profiles.yaml cloud.restore latest --no-cache --target /
   journalctl -fu restore-cloud   # wait for "Deactivated successfully"
   sudo chown "$USER:" ~/.config/rclone/rclone.conf   # Google Drive only: rclone may have saved it as root, and then `rp cloud` can't use it
   ```

   If Google refuses the login, [create a new token](./backups.md#set-up-the-cloud-repository) and put it in the vault. Delete `~/.config/rclone/rclone.conf` on the server, run `just deploy backup --limit pinas`, and start again at step 1.

   If you created encrypted folders again, put each new `gocryptfs.conf` back now. **If you skip this, the folder can't be opened after the next reboot.**

   ```bash
   sudo cp /root/primary-<name>.gocryptfs.conf /mnt/primary/.<name>.gocryptfs/gocryptfs.conf   # for each folder; change primary, in both places, for one on another drive
   ```

4. On a new server, go on with step 7 of [Rebuild the server](#rebuild-the-server). Otherwise go on with step 6 of [section 3](#3-replace-a-lost-drive). Both deploy everything, so that the files in `/opt/stacks` match `config/` again, and then restore the databases from the dumps.

The dumps come back to the folder they were in when the backup was made. If you changed `backup_local_enabled` since then, look in both [places](#2-restore-an-apps-database).

## 6. Replace a lost laptop or vault password

### If you lost the laptop

The servers keep running without it. You need your files on a new laptop, and an SSH key that the servers accept.

1. Follow steps 1 and 2 of [Set up a second laptop](./config.md#set-up-a-second-laptop). They get `config/` from its [git repository](./config.md#keep-config-in-git), and the vault password from your password manager.
2. Install Tailscale on the laptop and sign in, if your servers use it.
3. Create an SSH key, if you didn't get the old one back from a backup of the laptop:

   ```bash
   ssh-keygen -t ed25519           # -t: the kind of key; it is saved as ~/.ssh/id_ed25519
   cat ~/.ssh/id_ed25519.pub       # the public key, one line
   ```

4. Add that line to `~/.ssh/authorized_keys` on each server. To get in, use another device that still has a key, or connect a keyboard and a screen and log in with your password. If the server accepts passwords over SSH, `ssh-copy-id <user>@<server's address>` adds the line for you.

   If you can't get in at all, reinstall the OS and follow [Rebuild the server](#rebuild-the-server). Your data drives keep their data.
5. In `config/inventory.yml`, check that `ansible_ssh_private_key_file` names the new key. Put the public key in `ssh_authorized_keys` in `config/group_vars/all/vars.yml`, take the old one out, and run `just deploy base`.

**If the laptop was stolen**, someone may have its SSH key and the vault password. Remove the laptop in the Tailscale admin console, and delete its key from `~/.ssh/authorized_keys` on every server, because a deploy never removes one. Take away its access to your private git repository. Then change the vault password, in the `ansible/` folder:

```bash
# write the new password in config/.vault-pass.new first
ansible-vault rekey --new-vault-password-file ../config/.vault-pass.new ../config/group_vars/all/vault.yml ../config/host_vars/*/vault.yml
mv ../config/.vault-pass.new ../config/.vault-pass   # and save it in your password manager
```

The thief can still open the old vault files with the old password, so change what is in them too. Create new Cloudflare tokens and revoke the old ones, change the passwords in `vault_users`, and deploy. Don't change `vault_restic_password`: [the backups open only with the old one](./backups.md#every-backup-fails-after-vault_restic_password-changed).

**If you have no copy of `config/`**, you have to write it again. `/etc/fstab` on the server lists its drives, and the folders in `/opt/stacks` are its apps. For the secrets, follow the steps below.

### If you lost the vault password

First look for it in `config/.vault-pass` on any laptop that you deployed from. If it is gone, the vault files can't be opened again, but a running server still has most of the secrets in plain files. **Don't deploy before step 5**, or the server gets passwords that don't match your data.

1. Copy the restic password from `~/.restic-password` on the server to your password manager. You need it for every restore.
2. Collect the other secrets on the server:

   | Where | What |
   |---|---|
   | `/opt/stacks/<app>/.env` | An app's secrets. `IMMICH_DB_PASSWORD` is `vault_immich_db_password` in the vault. |
   | `~/.config/rclone/rclone.conf` | The Google Drive login: what comes after `token =` is `vault_rclone_gdrive_token` |
   | `/opt/stacks/scripts/alert.conf` | The addresses and logins for alerts |

3. Move every old `vault.yml` in `config/group_vars/all/` and `config/host_vars/*/` out of `config/`, and `config/.vault-pass` too if there is one. Then create new ones, for each server:

   ```bash
   just setup pinas   # makes a new vault password, and vault files with new random secrets
   ```

   Save the new `config/.vault-pass` in your password manager.
4. Replace the random secrets with the ones you collected. The most important are `vault_restic_password` and the database passwords. The command also listed secrets that it can't make. Create those again where they come from, such as the tokens at Cloudflare. The people in `vault_users` get new passwords.

   ```bash
   just edit vault --all
   just edit vault --host pinas
   ```

5. Run `just preview '' --limit pinas`. If you copied everything correctly, the tasks `Write restic password file` and `Write the immich .env` (one for each app) say `ok`. If one says `changed`, a secret in it is different. Fix that first, and then deploy.
