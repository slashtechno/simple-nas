# Encryption at rest

Optional. List folders in `encrypted_folders` (the *listed folders*) and [gocryptfs](https://nuetzlich.net/gocryptfs/) stores their files encrypted. You unlock them by hand after each boot. To start: [Set up a folder](#set-up-a-folder).

## Unlocking

After every boot, from your computer (in `ansible/`):

```bash
just unlock pinas              # asks for the passphrase once, mounts every locked folder, starts what waits for them
just encryption-status pinas   # each folder: unlocked, LOCKED or "no files"; and the containers waiting for a locked one
just lock pinas                # stops the containers that use the folders, then unmounts them
```

The recipes run `sudo /opt/services/scripts/unlock.sh` (plain, `--status` or `--lock`) over SSH; on the host, run the script itself.

- A wrong passphrase stops the unlock. A folder it cannot unlock is reported and the others are unlocked. A folder fails when it was never set up, its drive is not mounted ("no files" in the status), or it is not empty (move the files away first).
- Until you unlock, services that use a listed folder do not run ([which](#containers-and-locked-folders)), and **no backup runs**.
- Lock refuses while a backup runs. If a folder stays busy, it names it; `sudo fuser -vm <folder>` lists what holds it. The next unlock starts the containers the lock stopped, and no others.

## Alert while locked

Two minutes after each boot the host sends one alert if a listed folder is locked or has no encrypted files. It names the folders and how to unlock: the [unlock page](#unlock-page)'s address when the host runs it, else the command. A lock you made on purpose is not reported.

- **On or off:** `unlock_alert_to`, the name of a destination in `ntfy_destinations` ([ntfy alerts](./operate.md#alerts)). `""` (the default) is off.
- The message also goes to the system log (`journalctl -t unlock`).

An ntfy whose data is in a listed folder cannot send it ([what stays up](#which-folders-to-list)).

## Unlock page

A web page that shows, unlocks and locks the host's listed folders: the `unlock-page` stack, at `https://unlock.<first of caddy_private_domains>` behind Tinyauth. It has no login of its own, so it needs the `caddy` and `tinyauth` stacks on the same host, a name in `caddy_private_domains` and a listed folder; the deploy stops without them.

1. Keep `caddy_data_dir` and `tinyauth_data_dir` outside every listed folder (the deploy checks).
2. Add `unlock-page` to the host's `stacks` and deploy:

   ```bash
   just deploy encryption,unlock-page --limit pinas   # the role installs the host's socket, the stack the page
   ```

3. Check it from the host:

   ```bash
   docker exec unlock-page python3 app.py check   # prints the status; exits 1 if the page cannot reach the host
   ```

**Unlock** asks for the passphrase, which nothing stores. **Lock** asks first, then does what `just lock` does.

**Outside the tailnet:** the page opens only where the private names resolve. To reach it through Cloudflare, publish it as in [Cloudflare: add a public hostname](./web-and-login.md#public-hostnames-cloudflare), and give every user a TOTP secret. Cloudflare ends TLS, so on that route it can see the passphrase you type.

**To remove it:** take `unlock-page` out of `stacks`, then:

```bash
just deploy encryption --limit pinas   # removes the socket and the request script
just remove pinas unlock-page          # stops the container, deletes its folder
```

<details>
<summary>How the page talks to the host, and what an intruder can do</summary>

The page holds no SSH key and no passphrase. It connects to a socket only root can use (`/run/unlock-page/unlock.sock`, mounted read-only) and sends one word, `unlock`, `lock` or `status`, plus the passphrase on the next line for `unlock`. For each connection systemd runs `unlock-page-request.sh` as root, which compares the word with those three and runs one fixed `unlock.sh` command. The passphrase reaches `unlock.sh` on standard input, never a file, argument or log. Tinyauth sees only the headers, not the passphrase. The page refuses a POST from another site's `Origin`. `ansible/tests/test_unlock_page.py` tests the request script.

Someone who gets past Tinyauth can press Lock (services stop), but cannot unlock without the passphrase or read files through the page.

If the page cannot reach the host, on the host:

```bash
systemctl status unlock-page.socket                                    # is the socket listening?
journalctl -u 'unlock-page@*'                                          # one unit per request; a refused one shows as failed
echo status | sudo socat - UNIX-CONNECT:/run/unlock-page/unlock.sock   # one request by hand (apt install socat)
```

</details>

## Set up a folder

Run a backup first if the folder holds data. Once a folder is listed, the backups refuse to run while it is locked.

1. Add the path to `encrypted_folders` ([which folders](#which-folders-to-list)) and deploy:

   ```bash
   just deploy encryption,backup --limit pinas   # installs the scripts; the backup learns the folder
   ```

2. Stop the containers that use the folder (`docker stop <name>`; the script lists any still running).
3. Run the script in a terminal:

   ```bash
   ssh -t pinas                                                         # -t: a terminal for the passphrase prompt
   sudo /opt/services/scripts/setup-encrypted-folder.sh /mnt/data/appdata
   ```

   It moves the existing files in and checks them by checksum. After a lost connection, run it again. The drive needs free space for the folder's size plus 2% (it checks first).
4. **Save the master key and the settings** it printed in your password manager, the key as one line. Copy each `gocryptfs.conf` off the host too.
5. Start the containers. Do steps 3 to 5 in one sitting.

- **New host:** deploy `storage,base,encryption` first (the folder must exist), set up each folder, then deploy everything.
- **One passphrase for all folders:** the unlock asks once and tries it on each.
- **Checksum mismatch:** nothing is deleted; files may be split between the folder and `<folder>.plain`. Look in both, then run it again.
- **Owner changes:** change a folder's owner **while unlocked**; a change while locked is lost.
- **Old plain data:** deleting files does not wipe them. Re-format a drive that held plain data before it leaves your hands.

### Which folders to list

List data folders, never a drive's mount point (the encrypted files would land on the root drive). With one drive at `/mnt/data` holding the `fast` and `primary` roles ([drives.md](./drives.md#examples)):

```yaml
encrypted_folders:
  - /mnt/data/appdata  # fast_appdata_dir and primary_appdata_dir: every service's data (compose files stay on the root drive)
  - /mnt/data/stacks   # dockge_stacks_dir
  - /mnt/data/shared   # copyparty_shared_dir: Copyparty's folders that name no dir
```

- With `fast` and `primary` on two drives, list `appdata` on each. A Copyparty folder with its own `dir` needs its own entry.
- The deploy stops when a folder is listed twice, sits inside another, or is or holds something needed to log in and unlock: `scripts_dir`, the ansible user's home, `/root`, `/etc`, `/usr`, `/boot`, `/var/lib` or Docker's storage.
- Writes are the slow part, and databases write often: try your real workload first ([speed](#how-it-works)).

**What stays up while locked:** a service whose data is outside every listed folder. To keep one up, point its data setting (`just settings _dir`) at a plain folder such as `/mnt/data/plain/ntfy`, and move the data there while it is stopped. The defaults put these three under `fast_appdata_dir`:

| Data | Setting | While it is locked |
|---|---|---|
| ntfy | `ntfy_data_dir` | No alerts from this host. Use an ntfy on another host, or keep this plain. |
| Caddy | `caddy_data_dir` | No web access to any service. Refused on a host with the unlock page. |
| Tinyauth | `tinyauth_data_dir` | No Tinyauth login. Refused on a host with the unlock page. |

## Keys and recovery

The passphrase locks the master key, and the master key encrypts the files ([how](#how-it-works)). Each folder has its own master key and `gocryptfs.conf`, in a hidden folder beside it: `/mnt/data/appdata` has `/mnt/data/.appdata.gocryptfs`.

### Show the master key

Needs the passphrase. In a terminal on the host:

```bash
sudo gocryptfs-xray -dumpmasterkey /mnt/data/.appdata.gocryptfs/gocryptfs.conf   # asks for the passphrase
```

It prints 64 characters on one line; the setup script prints the same key in dashed groups of eight. gocryptfs accepts either. The key opens every file: never paste it into a chat, ticket or log.

### Change the passphrase

Takes seconds; nothing is re-encrypted. It helps only if nobody copied `gocryptfs.conf`; if someone may have the conf and the passphrase, [make a new master key](#make-a-new-master-key).

1. For each folder, with the same new passphrase:

   ```bash
   sudo gocryptfs -passwd /mnt/data/.appdata.gocryptfs   # asks for the old, then the new passphrase
   ```

2. Run `just unlock pinas` (it hands the rewritten conf back to the backup user), then a backup. Older snapshots keep the old conf, which opens with the old passphrase.
3. Update your password manager and your off-host copy of `gocryptfs.conf`.

### Make a new master key

gocryptfs cannot change a master key: decrypt the folder and encrypt it again. Do this when someone may have had the master key. Every file is moved twice, so a large folder takes hours.

1. Run a backup. Stop the containers that use the folder.
2. Run `remove-encrypted-folder.sh` (step 2 of [Turning it off](#turning-it-off)); keep the folder in `encrypted_folders`.
3. When the plain files are correct: `sudo rm -r /mnt/data/.appdata.gocryptfs`.
4. Run `setup-encrypted-folder.sh` (step 3 of [Set up a folder](#set-up-a-folder)) and save the new key and settings.
5. Run a backup. Keep the old passphrase and key until the older snapshots expire.

### If gocryptfs.conf is lost

Per folder, easiest first:

1. **From a backup** (needs the passphrase): every backup keeps each `gocryptfs.conf`. Restore it into the `.gocryptfs` folder ([Restore: files](./backups.md#restore-files)) and unlock.
2. **From the master key:** recreate the conf in an empty folder with the cipher in the settings you saved, then copy the new `gocryptfs.conf` into the `.gocryptfs` folder. With the wrong cipher the mount works but every read fails with an input/output error:

   ```bash
   sudo gocryptfs -init -masterkey <key> <empty folder>            # saved settings show AES-GCM (GCMIV128)
   sudo gocryptfs -init -xchacha -masterkey <key> <empty folder>   # saved settings show XChaCha20Poly1305
   ```

3. **Whole `.gocryptfs` folder gone:** the encrypted files are gone too. [Set up](#set-up-a-folder) a new folder at the same path (a new master key: save it), then restore into it ([Restore: files](./backups.md#restore-files)). The local backup holds every listed folder (the deploy checks); the cloud backup only what `restic_cloud_rules` names ([backups.md](./backups.md#choosing-what-is-backed-up)).

<details>
<summary>Not sure which cipher the folder used</summary>

```bash
gocryptfs -ro -xchacha -masterkey=stdin /mnt/data/.appdata.gocryptfs <empty folder>   # -ro: read-only; stdin: paste the key, keeps it out of history
sha256sum <empty folder>/<a file>                                                  # input/output error: wrong cipher
fusermount -u <empty folder>                                                       # unmount, then try without -xchacha
```

</details>

## Turning it off

1. Stop the containers that use the folder.
2. Run the script in a terminal. It turns the folder back into plain files, checked by checksum, and keeps the encrypted files. It needs free space for the folder's size plus 2%; after a lost connection, run it again:

   ```bash
   ssh -t pinas                                                          # -t: a terminal for the passphrase prompt
   sudo /opt/services/scripts/remove-encrypted-folder.sh /mnt/data/appdata
   ```

3. Remove the path from `encrypted_folders`, run `just deploy encryption,backup --limit pinas`, and start the containers.
4. When everything works: `sudo rm -r /mnt/data/.appdata.gocryptfs`.

With no folder left, the deploy removes the scripts, the boot alert, the page's socket and the after-unlock folder if empty. gocryptfs stays installed.

## Containers and locked folders

Docker, SSH and Tailscale are on the root drive, so they run while folders are locked. A container sees what is at its mount when it starts.

| Container | While locked | After you unlock |
|---|---|---|
| Bind-mounts the folder, or one above it | Starts and sees it empty; writes fail ("Operation not permitted") | Restarted |
| Bind-mounts a folder inside it (`appdata/<service>`) | Never starts (state `created`, or `exited` after a reboot) | Started |
| Mounts no listed folder | Runs | Not touched |
| Stopped on purpose | Stays stopped | Stays stopped |
| Stopped by a lock | Stays stopped, across reboots too | Started |

`00-containers.sh` in the after-unlock folder does this, whatever the restart policy.

**Docker's own storage** (`docker_data_root`, with named volumes) cannot be in a listed folder: overlay2 does not run on FUSE. The shipped stacks keep data in bind mounts (their named volumes hold caches); do the same for private data in your own stacks ([Docker's own storage](./drives.md#dockers-own-storage)).

## What it protects

| Protects | Does not protect |
|---|---|
| A data drive lost, stolen, sold or repaired, without the root drive | A host that is running and unlocked |
| File contents and names | The number, size (to 4 KiB) and times of files |
| | The root drive: it holds the restic password and the Tailscale and Cloudflare logins ([the Cloudflare token](./web-and-login.md#web-addresses-and-https) can edit DNS), so a thief with the whole host can open the backups |
| | Backup logs (they list every path) and database dumps, unless you move them ([below](#dumps-and-backups)) |

Root runs scripts from `scripts_dir`, which the ansible user can write: where that user has passwordless sudo, the two are one boundary.

After a theft of the whole host, revoke the Cloudflare API and tunnel tokens and remove the host from Tailscale. A new `vault_restic_password` does not re-lock an existing repository.

Use a long random passphrase from a password manager: it is the weak point, not the 256-bit cipher.

## Dumps and backups

- **The backups refuse to run while a listed folder is locked**, and a lock refuses while a backup runs. restic reads each folder decrypted and encrypts it with `vault_restic_password`. It skips the encrypted copy but keeps each `gocryptfs.conf`. After the first backup, this prints one line per listed folder ([running restic](./backups.md#checking-backup-status)):

  ```bash
  restic ls latest | grep gocryptfs.conf
  ```

- **Dumps and backup logins are plain files by default:** the Immich, Gitea and Garage dumps (`service_dumps_dir`, on the backup drive with a local backup), the restic password (`restic_password_file`) and the Drive login (`rclone_config_dir`), both in the ansible user's home. Anyone with the host or the backup drive can read them. To lock them, point the three into a listed folder:

  ```yaml
  # config/host_vars/pinas/vars.yml
  restic_password_file: /mnt/data/appdata/backup-secrets/restic-password
  rclone_config_dir: /mnt/data/appdata/backup-secrets/rclone
  service_dumps_dir: /mnt/data/appdata/backup-secrets/service-dumps
  ```

  While unlocked, move the logins first (the deploy writes `rclone.conf` only where none exists, and the old one holds the refreshed token), then deploy:

  ```bash
  mkdir -m 700 /mnt/data/appdata/backup-secrets                            # as the ansible user
  mv ~/.restic-password /mnt/data/appdata/backup-secrets/restic-password
  mv ~/.config/rclone /mnt/data/appdata/backup-secrets/rclone
  just deploy backup --limit pinas                                         # from your computer
  ```

  Then delete the old dumps folder: the next backup writes fresh dumps. The backups never copy the password file or the rclone folder.

## How it works

Each listed folder is a live decrypted view; the encrypted files sit beside it in a hidden `.<name>.gocryptfs` folder on the same drive. Services and backups use the listed path, so no data setting changes.

<details>
<summary>Locked folders, after-unlock scripts, cipher and speed</summary>

- **Locked folder:** empty and immutable (`chattr +i`), so a container or deploy that runs too early fails instead of filling the drive underneath. Needs ext4, xfs or btrfs (elsewhere `unlock.sh` warns and mounts anyway). Root can remove the flag: a safety net, not a security boundary.
- **After-unlock scripts:** `unlock.sh` runs every `<name>.sh` in `encryption_hooks_dir` (default `/opt/services/scripts/after-unlock.d`) as root, in name order, with the mounted folders as arguments. The deploy writes only `00-containers.sh`; add your own beside it. A failing script does not stop the others, but the unlock exits with an error.
- **Cipher:** AES-GCM when the CPU has AES instructions, else XChaCha20-Poly1305 (a Raspberry Pi 4); both 256-bit. It is recorded in `gocryptfs.conf`, so the folder opens on any CPU (XChaCha20 needs gocryptfs 2.2+; on a Mac: gocryptfs and macFUSE). `gocryptfs -info <the .gocryptfs folder>` shows it.
- **Speed (Pi 4, USB stick):** writes 3 to 5 MB/s, reads about 65 MB/s; unencrypted, 7 to 39 MB/s and 126 MB/s.

</details>

<details>
<summary>How the keys work</summary>

- **Master key:** one random 32-byte key that encrypts everything. Made once, never changed, never typed. With it and the encrypted files, anyone can read them.
- **Passphrase:** what you type. It only locks the master key.
- **Salt and scrypt:** turn the passphrase into the lock key slowly, so each guess costs an attacker time.
- **`gocryptfs.conf`:** the locked master key, salt, scrypt settings and cipher. Not secret alone, but without it or the master key nothing opens.

```
passphrase + salt ──scrypt──▶ lock key
gocryptfs.conf: locked master key ──lock key──▶ master key (in RAM only)
.appdata.gocryptfs (encrypted) ◀──master key──▶ /mnt/data/appdata (decrypted view)
```

Locking (`umount`, or a reboot) drops the master key from RAM.

</details>
