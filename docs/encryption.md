# Encryption

Keep chosen folders encrypted on their drive, with [gocryptfs](https://nuetzlich.net/gocryptfs/), and unlock them with a passphrase after each boot. Switch: a path in `encrypted_folders` (none by default). Settings: `just settings encrypt` and `just settings unlock`.

## How it works

An encrypted folder is really two folders on the same drive. `/mnt/data/.appdata.gocryptfs` is hidden and holds the encrypted files. `/mnt/data/appdata` shows the same files decrypted, but only while the folder is unlocked. Apps and backups use the second path, so none of your other settings change.

```mermaid
flowchart LR
  pass["Your passphrase"] -- opens --> conf["gocryptfs.conf<br/>holds the master key, locked"]
  conf --> key["Master key<br/>in memory while unlocked"]
  files["/mnt/data/.appdata.gocryptfs<br/>encrypted files"] --> view["/mnt/data/appdata<br/>decrypted files"]
  key -- decrypts --> view
```

Your passphrase opens a random master key, which decrypts the files. A reboot clears that key from memory, so every folder is locked after a boot.

While a folder is locked, it looks empty and nothing can be written to it. Apps that keep their data in it don't start, and backups are skipped. When you unlock it, the apps start and a skipped backup runs. Backups copy the decrypted files, and restic encrypts them with its own password.

## Decide what to encrypt

### What it protects

Encryption protects a data drive that is lost, stolen, sold or sent for repair without the rest of the server. Whoever has the drive can't read the files or their names. They can still see the number, sizes and dates of the files.

It does not protect these:

- **A server that is running and unlocked.**
- **The backups, if the whole server is stolen.** The restic password is on the root drive, which is not encrypted, unless you [move it into an encrypted folder](#lock-the-dumps-and-backup-logins). Changing `vault_restic_password` after the theft doesn't help.
- **The Tailscale and Cloudflare logins**, which are on the root drive too. After a theft, remove the server in the Tailscale admin console and revoke the Cloudflare API and tunnel tokens ([web-access.md](./web-access.md)).
- **Database dumps and backup logs.** The dumps can be moved in the same way as the password.

### Which folders to list

List folders inside a drive, never the drive's own mount point. If one drive at `/mnt/data` holds everything, this covers it:

```yaml
encrypted_folders:
  - /mnt/data/appdata  # every app's data
  - /mnt/data/stacks   # the stacks you make in Dockge
  - /mnt/data/shared   # your files in Copyparty
```

With a `fast` and a `primary` drive, list `appdata` on both. A Copyparty folder that you put elsewhere with `dir` needs its own line.

### Keep an app up while locked

Listing `appdata` also locks the data of three apps you may need before you unlock. To keep one running, mount a folder that isn't encrypted in its place:

| App | While it is locked | The mount that keeps it running |
|---|---|---|
| `ntfy` | This server's ntfy sends nothing, not even the alert that a folder is locked | `/mnt/data/plain/ntfy:/var/lib/ntfy` |
| `caddy` | No app opens at its `https://` name | `/mnt/data/plain/caddy:/data` |
| `tinyauth` | Nobody can sign in through Tinyauth | `/mnt/data/plain/tinyauth:/data` |

The mount goes in a file for this server. Before you deploy it, stop the app and copy its data to the new folder ([drives.md](./drives.md#move-an-apps-data)).

```yaml
# config/stacks/ntfy/compose.pinas.yml
services:
  ntfy:   # the app's name, as in the table
    volumes: ["/mnt/data/plain/ntfy:/var/lib/ntfy"]
```

## Set up a folder

If the folder already holds data, run a backup first. The drive needs free space for a second copy of the folder, plus 2%. On a new server, do this before you deploy any apps ([setup.md](./setup.md)).

1. Add the path to `encrypted_folders` and deploy. This installs the scripts, but encrypts nothing yet. **Backups are skipped from now until the folder is set up,** so do all the steps in one sitting.

   ```bash
   just deploy encryption,backup --limit pinas   # backup: so that its checks know about the folder
   ```

2. On the server, make sure the folder exists. The deploy creates `appdata`; create any other yourself with `sudo mkdir -p <folder>`.
3. Stop the containers that use the folder, with `docker stop <name>`. If you miss one, the script in the next step names it and stops.
4. Run the setup script. It asks for a passphrase, moves the existing files in and compares their checksums. If the connection drops, run the same command again.

   ```bash
   ssh -t <user>@<server's address>   # -t: a terminal, for the passphrase prompt
   sudo /opt/stacks/scripts/setup-encrypted-folder.sh /mnt/data/appdata
   ```

   Use one long random passphrase for all your folders, because an unlock asks once and tries it on each. Ignore an error about another folder that you haven't set up yet.
5. Save the master key that the script prints, and the settings below it, in your password manager. Also copy `gocryptfs.conf` from the hidden folder to another machine. You need one of the two if that file is ever lost. The master key opens every file without the passphrase, so never paste it into a chat, ticket or log. To print it again:

   ```bash
   sudo gocryptfs-xray -dumpmasterkey /mnt/data/.appdata.gocryptfs/gocryptfs.conf   # asks for the passphrase
   ```

6. Start the containers again.

The old files are deleted but not wiped, so parts of them may still be readable. Overwrite the whole drive before you sell it or send it away.

## Unlock after a boot

From your laptop:

```bash
just unlock pinas              # asks for the passphrase, unlocks every folder, starts the apps that were waiting
just encryption-status pinas   # shows which folders are locked, and which containers wait for them
just lock pinas                # stops the containers that use the folders, then locks them
```

On the server, the same three are `sudo /opt/stacks/scripts/unlock.sh`, with `--status` or `--lock`. If a folder can't be unlocked, for example because its drive is missing, the script reports it and unlocks the others.

An unlock starts the containers that were waiting, and restarts those that ran but saw an empty folder. Containers that you stopped yourself stay stopped.

To be told after a boot that a folder is waiting, set `unlock_alert_to` to one of your `ntfy_destinations` ([alerts.md](./alerts.md)). The alert comes two minutes after the boot.

To start other software after an unlock, put a script whose name ends in `.sh` in `/opt/stacks/scripts/after-unlock.d`. It runs as root.

## Add the unlock page

This is a web page, at `https://unlock-page.<private domain>`, where you can unlock and lock the folders from a phone. It is behind Tinyauth and doesn't store the passphrase. Anyone that `app_users` lets into `unlock-page`, or into every app with `"*"`, can also lock the folders, which stops the apps ([login.md](./login.md#decide-who-may-open-an-app)).

1. Move [Caddy's and Tinyauth's data](#keep-an-app-up-while-locked) out of the encrypted folders. The page needs both, so the deploy stops if you skip this.
2. Add `unlock-page` to the server's `stacks` and deploy it with the parts it relies on:

   ```bash
   just deploy encryption,caddy,tinyauth,unlock-page --limit pinas
   ```

3. On the server, check that the page can reach the unlock script:

   ```bash
   docker exec unlock-page python3 app.py check   # prints the status of the folders
   ```

The page opens on your tailnet. If you publish it on the internet ([web-access.md](./web-access.md)), give every user a two-factor code first ([login.md](./login.md#add-two-factor-codes)). Cloudflare can then read the passphrase you type, because the tunnel's encryption ends there.

To remove the page, take it out of `stacks` and deploy everything.

## Lock the dumps and backup logins

Three things that the backup uses are outside your encrypted folders: the database dumps, the restic password and the Google Drive login. To encrypt them too, move them into a listed folder.

1. Set the new paths:

   ```yaml
   # config/host_vars/pinas/vars.yml
   restic_password_file: /mnt/data/appdata/backup-secrets/restic-password
   rclone_config_dir: /mnt/data/appdata/backup-secrets/rclone
   stack_dumps_dir: /mnt/data/appdata/backup-secrets/stack-dumps
   ```

2. While the folder is unlocked, move the files on the server. The last line is only for Google Drive. Don't let the deploy write that login again, because rclone keeps its latest token in the file.

   ```bash
   mkdir -m 700 /mnt/data/appdata/backup-secrets   # as the Ansible user; -m 700: nobody else can open it
   mv ~/.restic-password /mnt/data/appdata/backup-secrets/restic-password
   mv ~/.config/rclone /mnt/data/appdata/backup-secrets/rclone
   ```

3. Run `just deploy backup --limit pinas`, then delete the old `stack-dumps` folder (on the backup drive, if you have one). The next backup writes new dumps.

The monthly check of the backup needs the password too. If it is due while the folder is locked, it fails and sends an alert. Unlock, then run `sudo systemctl start backup-check`.

## Change the passphrase

This takes seconds, because the master key stays the same. If someone may have both the old passphrase and a copy of `gocryptfs.conf`, [make a new master key](#make-a-new-master-key) instead.

1. On the server, for each folder, set the same new passphrase:

   ```bash
   sudo gocryptfs -passwd /mnt/data/.appdata.gocryptfs   # asks for the old, then the new passphrase
   ```

2. Run `just unlock pinas`, even if the folders are unlocked. It makes the changed `gocryptfs.conf` readable for the backup again. Then run a backup.
3. Update your password manager and your copy of `gocryptfs.conf`. Older backups contain the old file, which still opens with the old passphrase.

## Make a new master key

Do this if someone may have the master key. A folder's key can't be changed, so you decrypt the folder and encrypt it again, which takes hours if it is large.

1. Run a backup.
2. [Turn encryption off](#turn-it-off) for the folder with the script, and delete the hidden folder as in its last step. Leave the path in `encrypted_folders`.
3. [Set up the folder](#set-up-a-folder) again from step 3, and save the new key.
4. Run a backup. Keep the old passphrase and key until the older backups have expired.

## Recover a lost gocryptfs.conf

The folder can't be opened without `gocryptfs.conf`. If the file is gone and you have no copy, there are two ways to get it back.

**From a backup.** The local backup keeps the file of each folder. The cloud backup has it only if you added its path. `rp` is the alias from [recover.md](./recover.md#before-you-start):

```bash
rp local.ls latest | grep gocryptfs.conf   # one line per folder
```

[Restore the file](./recover.md#1-restore-files-or-a-folder) into the hidden folder, then unlock with your passphrase.

**From the master key.** Make a new `gocryptfs.conf` in an empty folder, on any machine with gocryptfs 2.5 or later. The command depends on the cipher in the settings you saved with the key:

```bash
gocryptfs -version                                              # must be 2.5 or later: an older one ignores the key you give and makes a new one
sudo gocryptfs -init -masterkey=stdin <empty folder>            # if the saved settings say AES-GCM (GCMIV128)
sudo gocryptfs -init -xchacha -masterkey=stdin <empty folder>   # if they say XChaCha20Poly1305
```

It asks for a new passphrase, then for the master key. Copy the new `gocryptfs.conf` into the hidden folder and unlock. If every file then gives an input/output error, the cipher was the wrong one, so make the file again with the other command.

If the whole hidden folder is gone, the encrypted files are gone with it. [Set up a new folder](#set-up-a-folder) at the same path, save its new master key, and [restore the files](./recover.md#1-restore-files-or-a-folder) into it.

## Turn it off

This makes a folder plain again. The drive needs free space for a second copy of the folder, plus 2%.

1. Run a backup, then stop the containers that use the folder.
2. Run the script on the server. It moves the files out and compares their checksums. If the connection drops, run the same command again.

   ```bash
   ssh -t <user>@<server's address>   # -t: a terminal, for the passphrase prompt
   sudo /opt/stacks/scripts/remove-encrypted-folder.sh /mnt/data/appdata
   ```

3. Remove the path from `encrypted_folders`, run `just deploy encryption,backup --limit pinas`, and start the containers.
4. When everything works, delete the hidden folder. Only `gocryptfs.conf` and empty folders are left in it.

   ```bash
   sudo rm -r /mnt/data/.appdata.gocryptfs   # -r: with the folders inside
   ```

## Limits

- On a Raspberry Pi 4, writing to an encrypted folder is several times slower than writing to a plain one. Try your apps before you rely on it.
- The deploy refuses to encrypt a folder that the server needs to start or to let you log in, such as `/home/<user>`, `/etc` or Docker's storage.
- To change the owner of an encrypted folder, unlock it first. A change made while it is locked is lost.
- Only ext4, xfs and btrfs can block writes to a locked folder. On another filesystem the unlock prints a warning, and an app that starts too early can write plain files there.

## If it breaks

### The status shows `no files`

The hidden folder isn't there. Either you never set the folder up, or its drive is not mounted ([drives.md](./drives.md#if-it-breaks)).

### The unlock says a folder `is not empty`

Something wrote files there while the folder was locked. Move them somewhere else, then unlock again.

### The lock, setup or remove script says `A backup is running`, or the lock cannot unmount a folder

If a backup is running, wait until it finishes and run the command again. If the folder can't be unmounted, the lock lists what still uses it. Stop that program, or run `cd ~` in any shell that is inside the folder, then lock again. The containers that the lock already stopped stay down until you unlock.

### The setup or remove script reports a checksum mismatch

Nothing was deleted, but the files may be split between the folder and `<folder>.plain`. Look in both, then run the script again.

### The unlock page refuses to connect

Caddy isn't running. You can unlock over SSH meanwhile:

```bash
just unlock pinas                          # unlock without the page
just deploy caddy,tinyauth --limit pinas   # start Caddy and Tinyauth
```

### The unlock page cannot reach the host

On the server:

```bash
systemctl status unlock-page.socket              # is the socket listening?
journalctl -u 'unlock-page@*'                    # what each request did
docker exec unlock-page python3 app.py check     # send a request for the status
```
