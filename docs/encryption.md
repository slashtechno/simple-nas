# Encryption

Folders stored encrypted on their drive with [gocryptfs](https://nuetzlich.net/gocryptfs/), unlocked by hand after each boot. Switch: a path in `encrypted_folders` (none by default). Settings: `just settings encrypt`, and `unlock_alert_to`. Needs: nothing; the unlock page needs the `caddy` and `tinyauth` stacks.

## How it works

Each listed folder is a decrypted view. Its encrypted files sit beside it in a hidden folder on the same drive: `/mnt/data/appdata` has `/mnt/data/.appdata.gocryptfs`. Apps and backups use the listed path, so no other setting changes.

```
passphrase + salt ──scrypt──▶ lock key
gocryptfs.conf: locked master key ──lock key──▶ master key (in RAM only)
.appdata.gocryptfs (encrypted) ◀──master key──▶ /mnt/data/appdata (decrypted view)
```

A random master key encrypts the files. Your passphrase only locks that key inside `gocryptfs.conf`. A reboot or a lock drops the key from RAM, and the folder is then empty and immutable, so a container or deploy that runs too early fails instead of writing plain files underneath.

While a folder is locked, the containers that use it stay down and the backups are skipped. Unlocking mounts every folder and starts what waited, a skipped backup included. Backups read the decrypted files and encrypt them with the restic password; the local backup keeps each `gocryptfs.conf`. Each unlocked folder also has a control socket under `/run/gocryptfs`, which turns an encrypted name into its readable one, so the [daily disk check](./drive-health.md) can repair a damaged file inside it.

## Decide what to encrypt

### What it protects

It protects the contents and names of files on a data drive that is lost, stolen, sold or sent for repair without the root drive. It does not protect:

- A host that is running and unlocked.
- The number, size (to 4 KiB) and times of files.
- The root drive, which holds the restic password and the Tailscale and Cloudflare logins: a thief with the whole host can open the backups. After such a theft, revoke the Cloudflare API and tunnel tokens ([web-access.md](./web-access.md)) and remove the host from Tailscale. A new `vault_restic_password` does not re-lock an existing repository.
- Backup logs (they list every path) and database dumps, unless you [move them](#lock-the-dumps-and-backup-logins).

### Which folders to list

List data folders, never a drive's mount point: the encrypted files would land on the root drive. With one drive at `/mnt/data` holding `fast` and `primary`:

```yaml
encrypted_folders:
  - /mnt/data/appdata  # every app's data
  - /mnt/data/stacks   # your Dockge stacks
  - /mnt/data/shared   # copyparty_shared_dir
```

With `fast` and `primary` on two drives, list `appdata` on each. A Copyparty folder with its own `dir` needs its own entry.

### Keep an app up while locked

An app stays up while locked only when its data is outside every listed folder. Three whose data is under `appdata` as shipped:

| App | While it is locked |
|---|---|
| `ntfy` | No alerts from this host, the locked-folder alert included |
| `caddy` | No web access to any app |
| `tinyauth` | No Tinyauth login |

To keep one up, mount a plain folder on that host in its place, and move the data there while the app is stopped ([drives.md](./drives.md#move-an-apps-data)). The three mounts:

```yaml
# config/stacks/ntfy/compose.pinas.yml
services:
  ntfy:
    volumes: ["/mnt/data/plain/ntfy:/var/lib/ntfy"]
```

```yaml
# config/stacks/caddy/compose.pinas.yml
services:
  caddy:
    volumes: ["/mnt/data/plain/caddy:/data"]
```

```yaml
# config/stacks/tinyauth/compose.pinas.yml
services:
  tinyauth:
    volumes: ["/mnt/data/plain/tinyauth:/data"]
```

## Set up a folder

Run a backup first if the folder holds data. The folder must exist: the `storage` role creates each `appdata`, and you create any other (`sudo mkdir -p <folder>`). On a new host, do this before any stack writes into the folder ([setup.md](./setup.md)).

1. Add the path to `encrypted_folders` and deploy.

   ```bash
   just deploy encryption,backup --limit pinas   # encryption: installs the scripts; backup: its checks learn the folder
   ```

2. Stop the containers that use the folder (`docker stop <name>`; the script lists any still running).
3. Run the script in a terminal on the host. It asks for a passphrase, moves the existing files in and compares checksums. It also unlocks every other listed folder with that passphrase.

   ```bash
   ssh -t pinas                                                          # -t: a terminal for the passphrase prompt
   sudo /opt/stacks/scripts/setup-encrypted-folder.sh /mnt/data/appdata
   ```

4. Save the master key and the settings it printed in your password manager, and copy the folder's `gocryptfs.conf` off the host. The key opens every file: never paste it into a chat, ticket or log. To print it again:

   ```bash
   sudo gocryptfs-xray -dumpmasterkey /mnt/data/.appdata.gocryptfs/gocryptfs.conf   # asks for the passphrase
   ```

5. Start the containers. Do steps 3 to 5 in one sitting.

Use one long random passphrase for every folder: the unlock asks once and tries it on each. Deleting the old plain files does not wipe them, so reformat a drive that held plain data before it leaves your hands.

## Unlock after a boot

From your laptop:

```bash
just unlock pinas              # asks for the passphrase once, mounts every locked folder, starts what waits for them
just encryption-status pinas   # each folder: unlocked, LOCKED or "no files"; and the containers waiting for a locked one
just lock pinas                # stops the containers that use the folders, then unmounts them
```

On the host, the same three are `sudo /opt/stacks/scripts/unlock.sh`, with `--status` or `--lock`.

A folder that cannot be unlocked is reported and the others are unlocked. What each container does:

| Container | While locked | After you unlock |
|---|---|---|
| Bind-mounts the folder, or one above it without `rslave` | Starts and sees it empty; writes fail with "Operation not permitted" | Restarted |
| Bind-mounts a folder above it with `rslave` (Glances' `/mnt`) | Runs and sees it empty | Not touched: the files appear in it at once |
| Bind-mounts a folder inside it (`appdata/<app>`) | Never starts (state `created`, or `exited` after a reboot) | Started |
| Mounts no listed folder | Runs | Not touched |
| Stopped on purpose | Stays stopped | Stays stopped |
| Stopped by a lock | Stays stopped, across reboots too | Started |

A lock does not stop an `rslave` container either: the unmount takes the folder out of it. If the container holds a file open there, the lock fails and lists what holds it.

To start other software after an unlock, put a `<name>.sh` in `/opt/stacks/scripts/after-unlock.d`: the unlock runs each as root, in name order, with the mounted folders as arguments. A script that fails does not stop the others; the unlock then ends with an error.

Set `unlock_alert_to` to an `ntfy_destinations` name ([alerts.md](./alerts.md)) to get one alert two minutes after each boot while a folder is locked or has no encrypted files. A lock you made on purpose is not reported.

## Add the unlock page

A web page that shows, unlocks and locks the host's folders, at `https://unlock-page.<private domain>` behind Tinyauth. Unlock asks for the passphrase, which nothing stores. Whoever `app_users` names for `unlock-page`, or under `"*"`, may open it, and so lock the folders ([login.md](./login.md#decide-who-may-open-an-app)). A request that another website makes your browser send is refused.

1. Keep [Caddy's and Tinyauth's data](#keep-an-app-up-while-locked) outside every listed folder. The deploy refuses otherwise.
2. Add `unlock-page` to the host's `stacks` and deploy.

   ```bash
   just deploy encryption,caddy,tinyauth,unlock-page --limit pinas   # encryption: the host's socket; caddy: joins the page's network; tinyauth: the rule that opens its name; unlock-page: the page
   ```

3. Check it from the host.

   ```bash
   docker exec unlock-page python3 app.py check   # prints the status; exits 1 if the page cannot reach the host
   ```

The page opens only where the private names resolve. To use it off the tailnet, see [web-access.md](./web-access.md) and give every user a TOTP secret ([login.md](./login.md)); on a route through Cloudflare, Cloudflare ends TLS and can see the passphrase you type. Removing it takes a full deploy ([deploy.md](./deploy.md)).

## Lock the dumps and backup logins

The database dumps (`stack_dumps_dir`), the restic password (`restic_password_file`) and the Drive login (`rclone_config_dir`) are plain files outside the listed folders, readable by anyone with the host or the backup drive. To lock them, point the three into a listed folder:

```yaml
# config/host_vars/pinas/vars.yml
restic_password_file: /mnt/data/appdata/backup-secrets/restic-password
rclone_config_dir: /mnt/data/appdata/backup-secrets/rclone
stack_dumps_dir: /mnt/data/appdata/backup-secrets/stack-dumps
```

While unlocked, move the logins first (the deploy [keeps an existing `rclone.conf`](./backups.md#set-up-the-cloud-repository), and the old one holds the refreshed token), then deploy:

```bash
mkdir -m 700 /mnt/data/appdata/backup-secrets                            # as the Ansible user; -m 700: only that user gets in
mv ~/.restic-password /mnt/data/appdata/backup-secrets/restic-password
mv ~/.config/rclone /mnt/data/appdata/backup-secrets/rclone
just deploy backup --limit pinas                                         # from your laptop
```

Then delete the old dumps folder; the next backup writes fresh dumps.

## Change the passphrase

It takes seconds and re-encrypts nothing. It helps only if nobody copied `gocryptfs.conf`; if someone may have the conf and the old passphrase, [make a new master key](#make-a-new-master-key).

1. For each folder, with the same new passphrase:

   ```bash
   sudo gocryptfs -passwd /mnt/data/.appdata.gocryptfs   # asks for the old, then the new passphrase
   ```

2. Run `just unlock pinas`, which hands the rewritten conf back to the Ansible user, which runs the backups, then a backup. Older snapshots keep the old conf, which opens with the old passphrase.
3. Update your password manager and your off-host copy of `gocryptfs.conf`.

## Make a new master key

For when someone may have had the master key. gocryptfs cannot change one, so every file is decrypted and encrypted again, which takes hours on a large folder.

1. Run a backup.
2. [Turn it off](#turn-it-off), steps 1, 2 and 4, keeping the folder in `encrypted_folders`.
3. [Set up the folder](#set-up-a-folder) from step 3 and save the new key.
4. Run a backup. Keep the old passphrase and key until the older snapshots expire.

## Recover a lost gocryptfs.conf

Without the conf or the master key nothing opens the folder. Per folder, easiest first:

1. From a backup, with the passphrase. The local backup keeps each conf (the cloud one only under a path you add); after the first backup this prints one line per folder ([`rp`](./recover.md#before-you-start)):

   ```bash
   rp local.ls latest | grep gocryptfs.conf
   ```

   [Restore it](./recover.md#1-restore-files-or-a-folder) into the `.gocryptfs` folder and unlock.

2. From the master key. Make a new conf in an empty folder with the cipher in the settings you saved (the setup script picks AES-GCM on a CPU with AES instructions, else XChaCha20), then copy that `gocryptfs.conf` into the `.gocryptfs` folder.

   ```bash
   gocryptfs -version                                              # must be 2.5 or later: an older one ignores -masterkey here and makes a new key
   sudo gocryptfs -init -masterkey=stdin <empty folder>            # saved settings show AES-GCM (GCMIV128)
   sudo gocryptfs -init -xchacha -masterkey=stdin <empty folder>   # saved settings show XChaCha20Poly1305
   ```

   It asks for a new passphrase, then for the key. `-masterkey=stdin` keeps the key out of the shell history and the process list. Any machine with gocryptfs 2.5 can make the conf.

   If every read then fails with an input/output error, the cipher was the wrong one: make the conf again with the other.

3. The whole `.gocryptfs` folder is gone, and the encrypted files with it. [Set up](#set-up-a-folder) a new folder at the same path (a new master key: save it) and [restore](./recover.md#1-restore-files-or-a-folder) into it. The local backup holds every listed folder; the cloud only the paths you added.

## Turn it off

1. Run a backup and stop the containers that use the folder.
2. Run the script in a terminal on the host. It moves the files out into a plain folder and compares checksums. Moving them deletes each encrypted copy, so only `gocryptfs.conf` and empty folders stay behind.

   ```bash
   ssh -t pinas                                                           # -t: a terminal for the passphrase prompt
   sudo /opt/stacks/scripts/remove-encrypted-folder.sh /mnt/data/appdata
   ```

3. Remove the path from `encrypted_folders`, deploy, and start the containers.

   ```bash
   just deploy encryption,backup --limit pinas   # encryption: removes the folder's scripts; backup: its checks forget it
   ```

4. When everything works, delete what is left:

   ```bash
   sudo rm -r /mnt/data/.appdata.gocryptfs   # the empty encrypted folder and its gocryptfs.conf; -r: with its folders
   ```

With no folder listed, the deploy removes what the role wrote; gocryptfs stays installed ([deploy.md](./deploy.md)).

## Limits

- Writes are several times slower than plain on a Raspberry Pi 4, and databases write often. Try your real workload first.
- The setup and remove scripts need free space for the folder's size plus 2%. After a lost connection, run the same command again.
- The scripts take the folders from `/opt/stacks/scripts/encrypted-folders`, which the deploy writes from `encrypted_folders`: a folder you add there is known to them only after a deploy of `encryption`.
- The deploy refuses a folder inside another, and one that is or holds what logging in and unlocking need: `/opt/stacks/scripts`, the Ansible user's home, `/root`, `/etc`, `/usr`, `/boot`, `/var/lib` or Docker's storage ([why](./drives.md#limits)).
- Root runs scripts from `/opt/stacks/scripts`, which the Ansible user can write. Where that user has passwordless sudo, the two are one boundary.
- Change a folder's owner while it is unlocked; a change while locked is lost.
- The immutable flag on a locked folder is a safety net, not a security boundary: root can remove it. It needs ext4, xfs or btrfs; elsewhere the unlock warns and nothing stops writes into a locked folder.
- `gocryptfs.conf` records the cipher, so the encrypted folder opens on any machine with gocryptfs (2.2 or later for XChaCha20).

## If it breaks

### The status shows `no files`

The hidden `.gocryptfs` folder is missing: the folder was never set up, or its drive is not mounted ([drives.md](./drives.md#if-it-breaks)).

### The unlock says a folder `is not empty`

Files were written into the folder while it was not mounted. Move them away, then unlock again.

### The lock, setup or remove script says `A backup is running`, or the lock cannot unmount a folder

These refuse while a backup runs: run the same command again when it finishes. For a busy folder, the lock lists what still uses it: stop that program, or `cd ~` in a shell whose current folder is inside. The containers the lock stopped stay stopped until you lock again or unlock.

### The setup or remove script reports a checksum mismatch

Nothing is deleted. Files may be split between the folder and `<folder>.plain`: look in both, then run the script again.

### The unlock page refuses to connect

Caddy is not running (`docker ps -a --filter name=caddy`); the page goes through Caddy and Tinyauth. Start them, or unlock over SSH meanwhile:

```bash
just deploy caddy,tinyauth --limit pinas   # starts Caddy and Tinyauth
just unlock pinas                          # or: unlock without the page
```

### The unlock page cannot reach the host

On the host:

```bash
systemctl status unlock-page.socket                                    # is the socket listening?
journalctl -u 'unlock-page@*'                                          # one unit per request; a refused one shows as failed
docker exec unlock-page python3 app.py check                          # one status request through the socket, as the page sends it
```

<details>
<summary>How the unlock page talks to the host</summary>

The page holds no SSH key and no passphrase. It sends one word (`unlock`, `lock` or `status`) to a socket only root can use, and systemd runs one fixed `unlock.sh` command for it; the passphrase travels on standard input, never a file, argument or log. Someone who gets past Tinyauth can press Lock, which stops apps, but cannot unlock or read files.

</details>
