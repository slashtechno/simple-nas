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

## Unlock after a boot

Every restart of the server locks the folders. Until you unlock them, the apps that keep data in them stay down, a deploy can't start those apps, and backups are skipped.

**In a browser**, if you [added the unlock page](#add-the-unlock-page):

1. Open `https://unlock-page.pinas.example.com` (your own private domain) on a phone or computer that is connected to your tailnet, and sign in on the login page.
2. Type the passphrase and press **Unlock**. The answer comes after the apps have been restarted, so it can take a while.
3. The page says `ok` or `failed`, with the server's messages. Under Status, each folder should say `unlocked`.

The **Lock** button stops the apps that use the folders and locks them again.

**From your laptop:**

```bash
just unlock pinas              # asks for the passphrase, unlocks every folder, starts the apps that were waiting
just encryption-status pinas   # shows which folders are locked, and which containers wait for them
just lock pinas                # stops the containers that use the folders, then locks them
```

**On the server**, over SSH from any computer:

```bash
sudo /opt/stacks/scripts/unlock.sh            # unlock; asks for the passphrase
sudo /opt/stacks/scripts/unlock.sh --status   # show which folders are locked
sudo /opt/stacks/scripts/unlock.sh --lock     # lock
```

All three ways do the same. If a folder can't be unlocked, for example because its drive is missing, you get a message about it and the others are still unlocked. A wrong passphrase stops the unlock.

An unlock starts the containers that were waiting, and restarts those that ran but saw an empty folder. Containers that you stopped yourself stay stopped.

To be told after a boot that a folder is waiting, set `unlock_alert_to` to one of your `ntfy_destinations` ([alerts.md](./alerts.md#choose-where-alerts-go)). The alert comes two minutes after the boot, and has the address of the unlock page if you use it.

To start other software after an unlock, put a script whose name ends in `.sh` in `/opt/stacks/scripts/after-unlock.d`. It runs as root.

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

With a `fast` and a `primary` drive, list `appdata` on both. Don't list a folder inside another listed one. A Copyparty folder that you put elsewhere with `dir` needs its own line.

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
3. Stop the containers that use the folder, with `docker stop <name>`, and note their names for step 6. If you miss one, the script in the next step names it and stops.
4. Run the setup script. It asks for a passphrase, copies the existing files in, compares the two copies and then deletes the originals. If the connection drops, run the same command again.

   ```bash
   ssh -t <user>@<server's address>   # -t: a terminal, for the passphrase prompt
   sudo /opt/stacks/scripts/setup-encrypted-folder.sh /mnt/data/appdata
   ```

   Use one long random passphrase for all your folders, because an unlock asks once and tries it on each. Ignore an error about another folder that you haven't set up yet.
5. Save the master key that the script prints, and the settings below it, in your password manager. The master key opens every file without the passphrase, so never paste it into a chat, ticket or log. To print it again, on the server:

   ```bash
   sudo gocryptfs-xray -dumpmasterkey /mnt/data/.appdata.gocryptfs/gocryptfs.conf   # asks for the passphrase
   ```

   Also copy `gocryptfs.conf` from the hidden folder to another machine, one copy per folder. If that file is ever lost, you need the copy or the master key.

   ```bash
   scp <user>@<server's address>:/mnt/data/.appdata.gocryptfs/gocryptfs.conf appdata.gocryptfs.conf   # on your laptop
   ```

6. Start the containers again, with `docker start <name>`.

The old files are deleted but not wiped, so parts of them may still be readable. Overwrite the whole drive before you sell it or send it away.

## Add the unlock page

This is a web page, at `https://unlock-page.<private domain>`, where you can [unlock and lock the folders](#unlock-after-a-boot) from a phone or any browser. It needs `caddy`, `tinyauth` and a [private domain](./web-access.md#give-the-host-a-private-domain). It is behind Tinyauth and doesn't store the passphrase. Anyone that `app_users` lets into `unlock-page`, or into every app with `"*"`, can also lock the folders, which stops the apps ([login.md](./login.md#decide-who-may-open-an-app)).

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

To remove the page, take it out of `stacks` and deploy everything. You can still unlock from the laptop.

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

3. Run `just deploy backup --limit pinas`, then run a backup, which writes new dumps:

   ```bash
   sudo systemctl start backup-local   # on the server; backup-cloud if you only have the cloud backup
   ```

4. When `/mnt/data/appdata/backup-secrets/stack-dumps` has the new dumps, delete the old `stack-dumps` folder. It is on the backup drive, or in `/var/lib/backup-work` if you have only the cloud backup.

From now on you can't use the backup while the folder is locked, because its password is inside. The same password is in the vault as `vault_restic_password`. Keep a copy in your password manager.

The monthly check of the backup needs the password too. If it is due while the folder is locked, it fails and sends an alert. Unlock, then run `sudo systemctl start backup-check`.

To undo this, unlock the folder and move the files back:

```bash
mv /mnt/data/appdata/backup-secrets/restic-password ~/.restic-password   # as the Ansible user
mv /mnt/data/appdata/backup-secrets/rclone ~/.config/rclone              # only for Google Drive
```

Then remove the three settings, deploy `backup`, and run a backup. Delete `backup-secrets` when the new dumps are in the usual folder.

## Change the passphrase

This takes seconds, because the master key stays the same. You need the current passphrase. If you forgot it, see [Recover a lost gocryptfs.conf](#recover-a-lost-gocryptfsconf). If someone may have both the old passphrase and a copy of `gocryptfs.conf`, [make a new master key](#make-a-new-master-key) instead.

1. On the server, for each folder, set the same new passphrase:

   ```bash
   sudo gocryptfs -passwd /mnt/data/.appdata.gocryptfs   # asks for the old, then the new passphrase
   ```

2. Run `just unlock pinas`, even if the folders are unlocked. It makes the changed `gocryptfs.conf` readable for the backup again. Then run a backup.
3. Update your password manager and your copy of `gocryptfs.conf`. Older backups contain the old file, which still opens with the old passphrase.

## Make a new master key

Do this if someone may have the master key. A folder's key can't be changed, so you decrypt the folder and encrypt it again, which takes hours if it is large.

1. Run a backup with `sudo systemctl start backup-local` on the server, then stop the containers that use the folder.
2. Copy the files out of the encrypted folder, on the server. The path must still be in `encrypted_folders`, so don't change that setting.

   ```bash
   sudo /opt/stacks/scripts/remove-encrypted-folder.sh /mnt/data/appdata
   ```

3. When the script has ended with `is a plain folder again`, ignore the steps it prints. Look at a few files in the folder, then delete the hidden folder. Otherwise the old key would be used again.

   ```bash
   sudo rm -r /mnt/data/.appdata.gocryptfs   # -r: with everything inside
   ```

4. [Set up the folder](#set-up-a-folder) again from step 4, and save the new key. Do this right away, because the files are not encrypted now and backups are skipped.
5. Run a backup. Keep the old passphrase and key until the older backups have expired.

## Recover a lost gocryptfs.conf

The file `gocryptfs.conf` in the hidden folder holds the master key, locked with your passphrase. You can't unlock the folder if the file is gone, or if you forgot the passphrase. What to do depends on what you still have. The examples are for `/mnt/data/appdata`, whose hidden folder is `/mnt/data/.appdata.gocryptfs`.

| What you still have | Go to |
|---|---|
| The folder is still unlocked, and its files open | [The folder is still unlocked](#the-folder-is-still-unlocked) |
| The passphrase, and a copy of the file or a backup | [Put back a copy of the file](#put-back-a-copy-of-the-file) |
| The master key | [Make the file again from the master key](#make-the-file-again-from-the-master-key) |
| None of these, or the whole hidden folder is gone | [Start again from a backup](#start-again-from-a-backup) |

To see whether it is unlocked, run `sudo /opt/stacks/scripts/unlock.sh --status` on the server.

### The folder is still unlocked

**Don't lock it and don't restart the server.** The key is still in memory, so the files can be read until then. Follow [Make a new master key](#make-a-new-master-key) now. While the folder is unlocked, that needs neither the file nor the old passphrase.

### Put back a copy of the file

If you copied `gocryptfs.conf` to another machine during the setup, copy it back:

```bash
scp appdata.gocryptfs.conf <user>@<server's address>:gocryptfs.conf    # on the machine that has the copy
sudo cp ~/gocryptfs.conf /mnt/data/.appdata.gocryptfs/gocryptfs.conf   # on the server
```

If you have no copy, get it from a backup. The local backup keeps the file of each folder. The cloud backup has it only if you added its path. For the cloud, write `cloud` in place of `local`:

```bash
alias rp='resticprofile -c /opt/stacks/scripts/profiles.yaml'
rp local.find gocryptfs.conf   # the snapshots that have it, and its full path
sudo resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include /mnt/data/.appdata.gocryptfs/gocryptfs.conf --target /
```

If you [moved the backup's password](#lock-the-dumps-and-backup-logins) into the locked folder, these commands can't read it. Use restic itself, which asks for the password. It is `vault_restic_password` in the vault.

```bash
sudo restic -r /mnt/backup/restic-repo --no-cache find gocryptfs.conf
sudo restic -r /mnt/backup/restic-repo --no-cache restore <snapshot-id> --include /mnt/data/.appdata.gocryptfs/gocryptfs.conf --target /
```

Then [unlock](#unlock-after-a-boot). An older copy opens with the passphrase that you had at the time. A copy from before you [made a new master key](#make-a-new-master-key) doesn't fit the files.

### Make the file again from the master key

1. Make a new `gocryptfs.conf` in an empty folder, on the server or on any machine with gocryptfs 2.5 or later. The command depends on the cipher in the settings you saved with the key:

   ```bash
   gocryptfs -version                                              # must be 2.5 or later: an older one ignores the key you give and makes a new one
   sudo gocryptfs -init -masterkey=stdin <empty folder>            # if the saved settings say AES-GCM (GCMIV128)
   sudo gocryptfs -init -xchacha -masterkey=stdin <empty folder>   # if they say XChaCha20Poly1305
   ```

   It asks for a new passphrase, then for the master key. If you have other encrypted folders, use their passphrase, because an unlock tries one passphrase on all of them.
2. Test the new file on the server before you use it, because an unlock starts the apps. This shows the files without being able to change them:

   ```bash
   sudo mkdir /mnt/gocryptfs-test
   # -ro: read only; -config: the new file, in place of the one in the hidden folder
   sudo gocryptfs -ro -config <empty folder>/gocryptfs.conf /mnt/data/.appdata.gocryptfs /mnt/gocryptfs-test
   sudo ls -R /mnt/gocryptfs-test | head               # should show your folders
   sudo head -c 100 /mnt/gocryptfs-test/<some file>    # should show the start of the file
   sudo umount /mnt/gocryptfs-test
   sudo rmdir /mnt/gocryptfs-test
   ```

   If the files give an input/output error, the cipher was the wrong one. Make the file again in another empty folder, with the other command.
3. If there is an old `gocryptfs.conf`, whose passphrase you forgot, keep it somewhere else. Then copy the new one into the hidden folder:

   ```bash
   sudo mv /mnt/data/.appdata.gocryptfs/gocryptfs.conf ~/old-gocryptfs.conf   # only if there is one
   sudo cp <empty folder>/gocryptfs.conf /mnt/data/.appdata.gocryptfs/gocryptfs.conf
   ```

4. [Unlock](#unlock-after-a-boot) with the new passphrase. Save the passphrase and a copy of the new file.

### Start again from a backup

Without the hidden folder, or without both the passphrase and the master key, nobody can open the encrypted files. The files in a backup don't depend on them, because restic encrypts them with its own password.

1. On the server, check that the backup has your files, and note the snapshot's ID. These commands are for the local backup. For the cloud one, write `cloud` in place of `local`. If the backup's password is in the locked folder, use `sudo restic -r /mnt/backup/restic-repo --no-cache` in place of `rp local.`, as in [Put back a copy of the file](#put-back-a-copy-of-the-file).

   ```bash
   alias rp='resticprofile -c /opt/stacks/scripts/profiles.yaml'
   rp local.snapshots
   rp local.ls <snapshot-id> /mnt/data/appdata
   ```

2. Stop the backup timers, so that no backup saves the empty folder. An unlock also starts a backup that was skipped, so remove the script that does that. The deploy in step 6 puts both back.

   ```bash
   sudo systemctl stop backup-local.timer backup-cloud.timer backup-check.timer   # leave out the ones you don't have
   sudo rm -f /opt/stacks/scripts/after-unlock.d/50-backups.sh                    # starts a skipped backup after an unlock
   ```

3. If the hidden folder still exists, give it another name. Delete it when everything works again, or now if the drive has no space for a second copy. Backups copy it for as long as it exists, once they run again.

   ```bash
   sudo mv /mnt/data/.appdata.gocryptfs /mnt/data/appdata-unreadable
   ```

4. [Set up the folder](#set-up-a-folder) again from step 2, and save the new master key. Don't start the containers yet. The setup may have started some, so stop every container that uses the folder again.
5. Restore the files with the ID from step 1. `latest` could be a backup that ran after the folder became empty. Include only the folder itself and not the whole drive, because that would also bring back the old `gocryptfs.conf`.

   ```bash
   sudo resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include /mnt/data/appdata --target /
   ```

   If the backup's password was in this folder, that command has no password yet. Use restic itself:

   ```bash
   sudo restic -r /mnt/backup/restic-repo --no-cache restore <snapshot-id> --include /mnt/data/appdata --target /
   ```

   For the cloud backup, run `just deploy backup --limit pinas` on your laptop instead. It writes the password and the Google login from the vault into the new folder. That deploy also starts the backup timers again, so repeat step 2 after it. Then use the first command of this step, with `cloud`. If Google refuses the login, [create a new token](./backups.md#set-up-the-cloud-repository).

6. Follow steps 6 and 7 of [Replace a lost drive](./recover.md#3-replace-a-lost-drive). They start the apps and restore the databases, which the files alone don't bring back.

## Open a folder on another computer

If the server is broken but its drive still works, you can read the files on any Linux computer. You need the passphrase, and the hidden folder with the `gocryptfs.conf` in it.

Install gocryptfs there, with `sudo apt install gocryptfs` on Debian or Ubuntu. If the settings you saved with the master key say XChaCha20Poly1305, it must be version 2.2 or later. A Raspberry Pi 4 uses that cipher. Then connect the drive and run:

```bash
gocryptfs -version                                    # 2.2 or later for XChaCha20Poly1305
sudo mkdir -p /mnt/olddrive /mnt/unlocked
sudo mount -o ro /dev/sdX1 /mnt/olddrive              # ro: read-only; lsblk shows the drive's name
sudo gocryptfs -ro /mnt/olddrive/.appdata.gocryptfs /mnt/unlocked   # asks for the passphrase
sudo ls /mnt/unlocked                                 # your files
sudo umount /mnt/unlocked /mnt/olddrive               # when you have copied what you need
```

If `gocryptfs.conf` is missing, first [make it again from the master key](#make-the-file-again-from-the-master-key).

## Turn it off

This makes a folder plain again. Do it before you remove the folder from `encrypted_folders`, because the script only works on a folder in that list, and a deploy with an empty list removes the script. The drive needs free space for a second copy of the folder, plus 2%.

1. Run a backup, then stop the containers that use the folder.
2. Run the script on the server. It copies the files out and compares the two copies. If the connection drops, run the same command again.

   ```bash
   ssh -t <user>@<server's address>   # -t: a terminal, for the passphrase prompt
   sudo /opt/stacks/scripts/remove-encrypted-folder.sh /mnt/data/appdata
   ```

3. Remove the path from `encrypted_folders`, run `just deploy encryption,backup --limit pinas`, and start the containers.
4. When everything works, delete the hidden folder. It still has the whole encrypted copy, which takes up space and is included in backups until you delete it.

   ```bash
   sudo rm -r /mnt/data/.appdata.gocryptfs   # -r: with everything inside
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

### The setup or remove script says that files differ

The copy doesn't match the original for the files it names. Nothing was deleted: the setup script keeps the originals in `<folder>.plain`, and the remove script keeps them in the encrypted folder. Run the script again, which copies those files once more. If it names the same files again, check the drive ([drive-health.md](./drive-health.md)) before you go on.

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
