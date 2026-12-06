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

While a folder is locked, the containers that use it stay down and no backup runs. Unlocking mounts every folder and starts what waited. Backups read the decrypted files, encrypt them with the restic password, and keep each `gocryptfs.conf`.

## Decide what to encrypt

### What it protects

| Protects | Does not protect |
|---|---|
| A data drive lost, stolen, sold or sent for repair without the root drive | A host that is running and unlocked |
| File contents and names | The number, size (to 4 KiB) and times of files |
| | The root drive. It holds the restic password and the Tailscale and Cloudflare logins, so a thief with the whole host can open the backups |
| | Backup logs (they list every path) and database dumps, unless you [move them](#lock-the-dumps-and-backup-logins) |

After a theft of the whole host, revoke the Cloudflare API and tunnel tokens (the API token can edit DNS: [web-access.md](./web-access.md)) and remove the host from Tailscale. A new `vault_restic_password` does not re-lock an existing repository.

### Which folders to list

List data folders, never a drive's mount point: the encrypted files would land on the root drive. With one drive at `/mnt/data` holding `fast` and `primary`:

```yaml
encrypted_folders:
  - /mnt/data/appdata  # fast_appdata_dir and primary_appdata_dir: every service's data
  - /mnt/data/stacks   # dockge_stacks_dir
  - /mnt/data/shared   # copyparty_shared_dir
```

With `fast` and `primary` on two drives, list `appdata` on each. A Copyparty folder with its own `dir` needs its own entry.

A service stays up while locked only when its data is outside every listed folder. To keep one up, point its data setting (`just settings _dir`) at a plain folder such as `/mnt/data/plain/ntfy` and move the data there while it is stopped. Three whose data is under `appdata` by default:

| Data | While it is locked |
|---|---|
| `ntfy_data_dir` | No alerts from this host, the locked-folder alert included |
| `caddy_data_dir` | No web access to any app |
| `tinyauth_data_dir` | No Tinyauth login |

## Set up a folder

Run a backup first if the folder holds data. The folder must exist: the `storage` role creates each `appdata`, and you create any other (`sudo mkdir -p <folder>`). On a new host, do this before any stack writes into the folder ([setup.md](./setup.md)).

1. Add the path to `encrypted_folders` and deploy.

   ```bash
   just deploy encryption,backup --limit pinas   # encryption: installs the scripts; backup: its checks learn the folder
   ```

2. Stop the containers that use the folder (`docker stop <name>`; the script lists any still running).
3. Run the script in a terminal on the host. It asks for a passphrase, moves the existing files in and compares checksums.

   ```bash
   ssh -t pinas                                                          # -t: a terminal for the passphrase prompt
   sudo /opt/services/scripts/setup-encrypted-folder.sh /mnt/data/appdata
   ```

4. Save the master key and the settings it printed in your password manager, the key as one line. Copy the folder's `gocryptfs.conf` off the host too.
5. Start the containers. Do steps 3 to 5 in one sitting.

Use one long random passphrase for every folder: the unlock asks once and tries it on each, and the passphrase is the weak point, not the 256-bit cipher. Deleting the old plain files does not wipe them, so reformat a drive that held plain data before it leaves your hands.

## Unlock after a boot

From your laptop:

```bash
just unlock pinas              # asks for the passphrase once, mounts every locked folder, starts what waits for them
just encryption-status pinas   # each folder: unlocked, LOCKED or "no files"; and the containers waiting for a locked one
just lock pinas                # stops the containers that use the folders, then unmounts them
```

On the host, the same three are `sudo /opt/services/scripts/unlock.sh`, with `--status` or `--lock`.

A folder that cannot be unlocked is reported and the others are unlocked. The unlock starts the containers a lock stopped, and leaves alone the ones you stopped yourself.

Set `unlock_alert_to` to an `ntfy_destinations` name ([alerts.md](./alerts.md)) to get one alert two minutes after each boot while a folder is locked or has no encrypted files. It names the folders and how to unlock. A lock you made on purpose is not reported.

## Add the unlock page

A web page that shows, unlocks and locks the host's folders, at `https://unlock.<first caddy_private_domains entry>` behind Tinyauth. Unlock asks for the passphrase, which nothing stores.

1. Keep `caddy_data_dir` and `tinyauth_data_dir` outside every listed folder. The deploy refuses otherwise.
2. Add `unlock-page` to the host's `stacks` and deploy.

   ```bash
   just deploy encryption,unlock-page --limit pinas   # encryption: the host's socket; unlock-page: the page
   ```

3. Check it from the host.

   ```bash
   docker exec unlock-page python3 app.py check   # prints the status; exits 1 if the page cannot reach the host
   ```

The page opens only where the private names resolve, and the Cloudflare tunnel cannot reach it directly. To use it off the tailnet, see [web-access.md](./web-access.md), and give every user a TOTP secret ([login.md](./login.md)). On a route through Cloudflare, Cloudflare ends TLS and can see the passphrase you type.

To remove it, take `unlock-page` out of `stacks` and run a full deploy ([deploy.md](./deploy.md)).

## Lock the dumps and backup logins

The database dumps (`service_dumps_dir`), the restic password (`restic_password_file`) and the Drive login (`rclone_config_dir`) are plain files outside the listed folders, readable by anyone with the host or the backup drive. To lock them, point the three into a listed folder:

```yaml
# config/host_vars/pinas/vars.yml
restic_password_file: /mnt/data/appdata/backup-secrets/restic-password
rclone_config_dir: /mnt/data/appdata/backup-secrets/rclone
service_dumps_dir: /mnt/data/appdata/backup-secrets/service-dumps
```

While unlocked, move the logins first (the deploy writes `rclone.conf` only where none exists, and the old one holds the refreshed token), then deploy:

```bash
mkdir -m 700 /mnt/data/appdata/backup-secrets                            # as the ansible user; -m 700: only that user gets in
mv ~/.restic-password /mnt/data/appdata/backup-secrets/restic-password
mv ~/.config/rclone /mnt/data/appdata/backup-secrets/rclone
just deploy backup --limit pinas                                         # from your laptop
```

Then delete the old dumps folder; the next backup writes fresh dumps.

## Show the master key

```bash
sudo gocryptfs-xray -dumpmasterkey /mnt/data/.appdata.gocryptfs/gocryptfs.conf   # asks for the passphrase
```

It prints 64 characters on one line; the setup script prints the same key in dashed groups of eight, and gocryptfs accepts either. The key opens every file: never paste it into a chat, ticket or log.

## Change the passphrase

It takes seconds and re-encrypts nothing. It helps only if nobody copied `gocryptfs.conf`; if someone may have the conf and the old passphrase, [make a new master key](#make-a-new-master-key).

1. For each folder, with the same new passphrase:

   ```bash
   sudo gocryptfs -passwd /mnt/data/.appdata.gocryptfs   # asks for the old, then the new passphrase
   ```

2. Run `just unlock pinas`, which hands the rewritten conf back to the backup user, then a backup. Older snapshots keep the old conf, which opens with the old passphrase.
3. Update your password manager and your off-host copy of `gocryptfs.conf`.

## Make a new master key

For when someone may have had the master key. gocryptfs cannot change one, so the folder is decrypted and encrypted again; every file moves twice, which takes hours on a large folder.

1. Run a backup. Stop the containers that use the folder.
2. Run `remove-encrypted-folder.sh` ([Turn it off](#turn-it-off), step 2) and keep the folder in `encrypted_folders`.
3. When the plain files are correct: `sudo rm -r /mnt/data/.appdata.gocryptfs`.
4. Run `setup-encrypted-folder.sh` ([Set up a folder](#set-up-a-folder), step 3) and save the new key and settings.
5. Run a backup. Keep the old passphrase and key until the older snapshots expire.

## Recover a lost gocryptfs.conf

Without the conf or the master key nothing opens the folder. Per folder, easiest first:

1. From a backup, with the passphrase. Every backup keeps each conf; after the first backup this prints one line per folder ([`rp`](./recover.md#before-you-start)):

   ```bash
   rp local.ls latest | grep gocryptfs.conf
   ```

   [Restore it](./recover.md#1-restore-files-or-a-folder) into the `.gocryptfs` folder and unlock.

2. From the master key. Make a new conf in an empty folder with the cipher in the settings you saved, then copy that `gocryptfs.conf` into the `.gocryptfs` folder.

   ```bash
   sudo gocryptfs -init -masterkey <key> <empty folder>            # saved settings show AES-GCM (GCMIV128)
   sudo gocryptfs -init -xchacha -masterkey <key> <empty folder>   # saved settings show XChaCha20Poly1305
   ```

3. The whole `.gocryptfs` folder is gone, and the encrypted files with it. [Set up](#set-up-a-folder) a new folder at the same path (a new master key: save it) and [restore](./recover.md#1-restore-files-or-a-folder) into it. The local backup holds every listed folder; the cloud only the paths you added.

## Turn it off

1. Stop the containers that use the folder.
2. Run the script in a terminal on the host. It turns the folder back into plain files, compares checksums, and keeps the encrypted files.

   ```bash
   ssh -t pinas                                                           # -t: a terminal for the passphrase prompt
   sudo /opt/services/scripts/remove-encrypted-folder.sh /mnt/data/appdata
   ```

3. Remove the path from `encrypted_folders`, run `just deploy encryption,backup --limit pinas`, and start the containers.
4. When everything works: `sudo rm -r /mnt/data/.appdata.gocryptfs`.

With no folder listed, the deploy removes the scripts, the boot alert, the page's socket, and the after-unlock folder if it is empty. gocryptfs stays installed.

## Limits

- Writes are the slow part, several times slower than plain on a Raspberry Pi 4, and databases write often. Try your real workload first.
- The setup and remove scripts need free space for the folder's size plus 2%. After a lost connection, run the same command again.
- The deploy refuses a folder listed twice, one inside another, and one that is or holds what logging in and unlocking need: `scripts_dir`, the ansible user's home, `/root`, `/etc`, `/usr`, `/boot`, `/var/lib` or Docker's storage ([why](./drives.md#limits)).
- Root runs scripts from `scripts_dir`, which the ansible user can write. Where that user has passwordless sudo, the two are one boundary.
- Change a folder's owner while it is unlocked; a change while locked is lost.
- The immutable flag on a locked folder needs ext4, xfs or btrfs, and root can remove it. It is a safety net, not a security boundary.

## If it breaks

### "encrypted folders need attention"

The boot alert: a folder waits for the passphrase. [Unlock](#unlock-after-a-boot). The same text is in `journalctl -t unlock`.

### The status shows `no files`

The hidden `.gocryptfs` folder is missing: the folder was never set up, or its drive is not mounted ([drives.md](./drives.md#if-it-breaks)).

### The unlock says a folder `is not empty`

Files were written into the folder while it was not mounted. Move them away, then unlock again.

### The lock says `A backup is running`, or it cannot unmount a folder

A lock refuses while a backup runs: lock again when it finishes. For a busy folder, `sudo fuser -vm <folder>` lists what holds it. The containers the lock stopped stay stopped until you lock again or unlock.

### The setup or remove script reports a checksum mismatch

Nothing is deleted. Files may be split between the folder and `<folder>.plain`: look in both, then run the script again.

### Every read fails with an input/output error after rebuilding a conf

The conf was made with the wrong cipher. `gocryptfs -info <the .gocryptfs folder>` shows a conf's cipher. To test one against the files:

```bash
gocryptfs -ro -xchacha -masterkey=stdin /mnt/data/.appdata.gocryptfs <empty folder>   # -ro: read-only; stdin: paste the key, which keeps it out of the shell history
sha256sum <empty folder>/<a file>                                                  # input/output error: wrong cipher
fusermount -u <empty folder>                                                       # unmount, then try without -xchacha
```

### The unlock page cannot reach the host

On the host:

```bash
systemctl status unlock-page.socket                                    # is the socket listening?
journalctl -u 'unlock-page@*'                                          # one unit per request; a refused one shows as failed
echo status | sudo socat - UNIX-CONNECT:/run/unlock-page/unlock.sock   # one request by hand (apt install socat)
```

<details>
<summary>Which containers an unlock starts</summary>

Docker, SSH and Tailscale are on the root drive, so they run while folders are locked. A container sees what is at its mount when it starts. `00-containers.sh` in the after-unlock folder handles each case, whatever the restart policy:

| Container | While locked | After you unlock |
|---|---|---|
| Bind-mounts the folder, or one above it | Starts and sees it empty; writes fail with "Operation not permitted" | Restarted |
| Bind-mounts a folder inside it (`appdata/<service>`) | Never starts (state `created`, or `exited` after a reboot) | Started |
| Mounts no listed folder | Runs | Not touched |
| Stopped on purpose | Stays stopped | Stays stopped |
| Stopped by a lock | Stays stopped, across reboots too | Started |

After mounting, `unlock.sh` runs every `<name>.sh` in `encryption_hooks_dir` as root, in name order, with the mounted folders as arguments. The deploy writes only `00-containers.sh`; add your own beside it to start other software. A failing script does not stop the others, but the unlock exits with an error.

</details>

<details>
<summary>How the unlock page talks to the host</summary>

The page holds no SSH key and no passphrase. It connects to a socket only root can use (`/run/unlock-page/unlock.sock`, mounted read-only) and sends one word, `unlock`, `lock` or `status`, plus the passphrase on the next line for `unlock`. For each connection systemd runs `unlock-page-request.sh` as root, which compares the word with those three and runs one fixed `unlock.sh` command. The passphrase reaches `unlock.sh` on standard input, never a file, argument or log. Tinyauth sees only the headers. The page refuses a POST from another site's `Origin`. Someone who gets past Tinyauth can press Lock, which stops services, but cannot unlock without the passphrase or read files through the page.

</details>

<details>
<summary>The cipher</summary>

The setup script picks AES-GCM when the CPU has AES instructions, else XChaCha20-Poly1305 (a Raspberry Pi 4); both are 256-bit. The choice is recorded in `gocryptfs.conf`, so the folder opens on any CPU. XChaCha20 needs gocryptfs 2.2 or later; on a Mac, gocryptfs and macFUSE.

</details>
