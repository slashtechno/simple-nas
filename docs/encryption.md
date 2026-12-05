# Encryption at rest

Optional. List folders in `encrypted_folders` (the *listed folders*) and [gocryptfs](https://nuetzlich.net/gocryptfs/) stores their files encrypted. You unlock them by hand after each boot. A full walk-through on a new host: [quick-start.md](./quick-start.md).

| I want to | Go to |
|---|---|
| Unlock after a reboot, or lock again | [Unlocking](#unlocking) |
| Unlock or lock from a browser | [Unlock page](#unlock-page) |
| Get an alert when a host waits for the passphrase | [Alert while locked](#alert-while-locked) |
| Encrypt a folder | [Set up a folder](#set-up-a-folder) |
| Show the master key, change the passphrase, make a new master key | [Keys and recovery](#keys-and-recovery) |
| Recover after losing `gocryptfs.conf` | [If gocryptfs.conf is lost](#if-gocryptfsconf-is-lost) |
| Stop encrypting a folder | [Turning it off](#turning-it-off) |
| Know what happens to containers | [Containers and locked folders](#containers-and-locked-folders) |
| Know what is and is not protected | [What it protects](#what-it-protects) |
| Check backups still work | [Dumps and backups](#dumps-and-backups) |

## Unlocking

After every boot:

```bash
ssh <host>
sudo /opt/services/scripts/unlock.sh      # asks for the passphrase once
```

- It mounts each locked folder, then runs the scripts in `after-unlock.d`. On an unlocked host it does nothing.
- A wrong passphrase stops the script. If it cannot unlock one folder, it reports that folder and unlocks the others. A folder fails when you never set it up, or when it is not empty (move the files away first).
- From your computer: `just unlock <host>`, `just lock <host>` and `just encryption-status <host>` for the status below.
- `sudo .../unlock.sh --status` shows each folder as unlocked, locked, or without encrypted files (never set up, or its drive is not mounted). It also lists the containers that wait for a locked folder. It changes nothing.
- The passphrase can come from standard input: `printf %s "$PASSPHRASE" | sudo .../unlock.sh`.
- Until you unlock, services that use an encrypted folder see it empty or do not start ([containers](#containers-and-locked-folders)), and **no backup runs**. What still works depends on where its data is: see [Which folders to list](#which-folders-to-list).
- To lock again, stop the containers that use a folder and unmount every folder. It refuses while a backup runs and names a busy folder. The next unlock starts the containers the lock stopped, and no others:

  ```bash
  just lock <host>                                  # from your computer
  sudo /opt/services/scripts/unlock.sh --lock       # or on the host
  fuser -vm <folder>                                # lists the processes holding a busy folder
  ```

## Alert while locked

Two minutes after each boot the host sends one alert if a listed folder is locked or has no encrypted files (the drive is not mounted, or the folder was never set up). It names those folders and the way to unlock: the [page](#unlock-page)'s address, or the command on the host. A lock you made on purpose is not reported: the alert runs only at boot.

- **On or off:** `unlock_alert_to`, the name of a destination in `ntfy_destinations` ([ntfy alerts](./services.md#ntfy-failure-alerts)). With `""` there is no alert and no cron job.
- **Also:** the message goes to the system log (`journalctl -t unlock`).

Do not keep the ntfy of this host in a locked folder: it cannot alert you then ([What it protects](#what-it-protects)).

## Unlock page

The unlock page is a web page on the host. It shows the listed folders, unlocks them and locks them. It is the `unlock-page` stack: add it to the host's `stacks`. Tinyauth protects it at `https://unlock.<domain>`. The page has no login of its own, so it needs `tinyauth_enabled`, `caddy_enabled` and a private domain; the deploy stops without them. `just unlock` and `just lock` work without it.

Set it up once:

1. List the folders to encrypt ([which folders](#which-folders-to-list)). Keep `caddy_data_dir` and `tinyauth_data_dir` outside every listed folder. The deploy stops when a listed folder holds one of them, or holds the page's own folder.
2. Add `unlock-page` to `stacks` and run `just deploy encryption,unlock-page --limit <host>`. The encryption role installs the socket, the stack the page. Each host runs its own page.
3. Run `docker exec unlock-page python3 app.py check`. It prints the host's status. It exits with 1 when the page cannot reach the host.

**Unlock** asks for the passphrase, unlocks the folders and starts the containers that wait for them. Nothing stores the passphrase: type it for each unlock, or let your password manager fill it in. **Lock** asks you first. It then stops those containers and unmounts the folders, as `unlock.sh --lock` does.

**Outside the tailnet:** like every Tinyauth site, the page opens only where the private names resolve. That is on the tailnet. To open it through Cloudflare, publish the page and the login under the private domain. Follow [Reach a protected service from outside the tailnet](./auth-reference.md#reach-a-protected-service-from-outside-the-tailnet) and use `unlock` where it says `dockge`. Cloudflared, Caddy and Tinyauth are on the root drive, so they run while the folders are locked. Give every user a `totp` secret (a one-time code from an authenticator app). Cloudflare ends TLS, so on that route it can see the passphrase you type.

<details>
<summary>How it works, and what a thief can do</summary>

The page is a container. It has no key. It connects to a socket (`/run/unlock-page/unlock.sock`, mode 0600, so only root can use it) and sends one word: `unlock`, `lock` or `status`. For `unlock` it sends the passphrase you typed on the next line. For each connection, systemd starts `unlock-page-request.sh` as root. The script compares the word with those three strings and runs one fixed command for each. It pipes the passphrase to `unlock.sh` on standard input, so the passphrase is in no file, argument, environment variable or log. Caddy forwards only the request's headers to Tinyauth, so Tinyauth never sees it.

- The script never runs, expands or inserts text from the connection. It reads at most 16 characters for the word and 1024 for the passphrase line. It answers any other word with "unknown request". `tests/test_unlock_page.py` sends it shell syntax, long input and extra lines.
- `unlock.sh` accepts only no argument, `--status`, `--lock` and `--alert` (cron's; the page never sends it).
- The page's container mounts the socket's folder read-only.
- The page refuses a POST whose `Origin` is another site. A page on another site cannot press Lock for you.

A person who gets past Tinyauth, or a container on the same Docker network, can press Lock. The worst result is stopped services. That person cannot unlock without the passphrase, and cannot log in or read files through the page. A host that is switched off holds no passphrase ([What it protects](#what-it-protects)).

To remove the page, take `unlock-page` out of `stacks` and run `just deploy encryption --limit <host>`, which removes the socket and the script, then stop the container on the host with `docker compose --project-directory /opt/services/unlock-page down`.

If the page cannot reach the host:

- `systemctl status unlock-page.socket` shows whether the socket listens.
- `journalctl -u 'unlock-page@*'` shows each request. A request that the script refuses shows as a failed unit.
- `echo status | sudo socat - UNIX-CONNECT:/run/unlock-page/unlock.sock` sends one request by hand. Install `socat` with apt.
</details>

## Set up a folder

Do this **before the service first starts**, or it writes plain files into the folder. Run a backup first if the folder already holds data. Once you list a folder, the backups refuse to run until you unlock it ([why](#dumps-and-backups)).

1. Add the paths to `encrypted_folders` ([which folders](#which-folders-to-list)) and run `just deploy encryption,backup --limit <host>`.
2. Stop the containers that use the folder (`docker stop <name>`). The script lists any that are still running.
3. Run the script for each folder, in a terminal. It asks for the passphrase and shows the master key only in a terminal. Over SSH, `ssh -t <host>` gives one:

   ```bash
   sudo /opt/services/scripts/setup-encrypted-folder.sh /mnt/data/photos
   ```

   The script does these steps. Each one checks what is already done, so after a lost connection run the same command again.
   - It takes checksums of the existing files, and renames the folder to `photos.plain`.
   - It creates the encrypted files and mounts the folder. The folder keeps the owner and mode of the old one.
   - It moves the files in, compares checksums, and removes `photos.plain` when they match. The drive needs free space equal to the folder's size plus 2%. The plain files stay until rsync deletes them, which is late, so both copies can exist at once and the space in use can reach twice the folder's size. The script checks the free space first and stops if there is not enough.
4. **Save the master key and the settings** the script printed in your password manager. The key is one value that the terminal wraps over two lines. Save it as one line ([its format](#show-the-master-key)). A copy of each `gocryptfs.conf` off the host is cheap insurance.
5. Start the containers. Do steps 3 to 5 in one sitting.

On a new host, do `just deploy storage,common --limit <host>` first, deploy everything after the last folder. Use one passphrase for all folders: `unlock.sh` asks once and tries it on each.

If the script reports a checksum mismatch, it deletes nothing. The files are then split between `photos` and `photos.plain`. Look in both. Then run the script again. A power cut can lose the one file being moved.

A service that runs as another user needs the folder's owner changed **while unlocked**. A change while locked is lost.

Removing files does not wipe them from a drive: re-format a drive that held plain data before it leaves your hands.

### Which folders to list

List the folders that hold data, not a drive's mount point. `/mnt/data` would put the ciphertext on the root drive, and a formatted drive is not empty because of `lost+found`. With the default paths and one drive at `/mnt/data` holding `fast` and `primary` ([layout: storage.md](./storage.md#what-lives-where)):

```yaml
encrypted_folders:
  - /mnt/data/appdata  # `fast_appdata_dir` and `primary_appdata_dir`: every service's data, the compose files stay on the root drive
  - /mnt/data/stacks   # Dockge stacks
  - /mnt/data/shared   # Copyparty's folders that name no `dir`, `files` among them
```

- A listed folder must not sit inside another. The deploy fails if one does.
- The deploy also fails for a folder that is, or holds, something you need to log in and unlock: `scripts_dir`, your home folder, `/etc`, `/usr`, `/boot`, `/root`, `/var/lib` or `docker_data_root`.
- `appdata` includes every database, Immich's Postgres too. Writes are the slow part of encryption, and databases write often. Try your real workload before you list a folder that takes many writes ([speed on a Pi 4](#which-folders-to-list), in the toggle at the end of that section).
- A Copyparty folder with its own `dir` needs its own entry (or sits inside a listed folder).
- The defaults cover a service added later with its data under `fast_appdata_dir` or `primary_appdata_dir`. Anything else stays plain.
- With the fast and primary roles on two drives, list `appdata` on each (two entries).

**Choose what stays up while locked.** A service whose data is in a listed folder stops when the host is locked. A service whose data is outside every listed folder keeps running. To keep any service up, set its `*_data_dir` (`just settings data_dir` lists them) to a folder you do not list. Three are worth deciding on first:

| Data | Setting | If it is in a listed folder |
|---|---|---|
| ntfy | `ntfy_data_dir` | No alerts from this host until you unlock. The deploy does not stop you: it cannot know what you need. Use an ntfy on another host (a destination in `ntfy_destinations`), or keep this folder plain. |
| Caddy | `caddy_data_dir` | No web access to any service until you unlock. The deploy refuses it on a host with the [unlock page](#unlock-page). |
| Tinyauth | `tinyauth_data_dir` | No Tinyauth login until you unlock. The deploy refuses it on a host with the unlock page. |

The defaults put all three under `fast_appdata_dir` (`<fast drive>/appdata`), so listing it locks them. Use a plain folder such as `/mnt/data/plain/ntfy`, and move the existing folder there before the deploy, while the service is stopped.

<details>
<summary>Speed: Raspberry Pi 4 with a USB stick</summary>

Writes through the mount ran at 3 to 5 MB/s and reads at about 65 MB/s. The same stick without encryption wrote at 7 to 39 MB/s and read at 126 MB/s. Making a new master key moves every file twice, so 21 GB takes hours.

</details>

## Keys and recovery

The passphrase locks the master key, and the master key does the encrypting ([how the keys work](#how-it-works)). Each folder has its own master key and its own `gocryptfs.conf`.

### Show the master key

You need the passphrase, not the old printout. In a terminal on the host:

```bash
sudo gocryptfs-xray -dumpmasterkey <the .gocryptfs folder>/gocryptfs.conf    # asks for the passphrase
```

It prints the key as one line of 64 characters. The setup script prints the same key as eight groups of eight characters with dashes between them. gocryptfs accepts either form. The key opens every file in the folder, so show it only in a terminal you trust. Never paste it into a chat, a ticket or a log.

### Change the passphrase

It takes seconds: the master key stays the same and nothing is re-encrypted. Do it after you type the passphrase on a device you do not trust. That helps only if nobody copied `gocryptfs.conf`. If someone may have both the conf and the passphrase, [make a new master key](#make-a-new-master-key).

1. For each folder, in a terminal (`ssh -t <host>`): `sudo gocryptfs -passwd <the .gocryptfs folder>`. `-passwd` changes the passphrase of that one folder. Use the same new passphrase for all of them.
2. Run `sudo /opt/services/scripts/unlock.sh`. It gives the rewritten `gocryptfs.conf` to the ansible user, so backups can read it. Then run a backup. Older snapshots keep the old `gocryptfs.conf`, and it opens only with the old passphrase.
3. Update your password manager, and copy the new `gocryptfs.conf` off the host.

### Make a new master key

gocryptfs cannot change the master key of a folder. You decrypt the folder and encrypt it again. Do this when someone may have had the master key, or both the conf and the passphrase. The two moves read and write every file at the encrypted speed, so a large folder takes hours ([speed](#which-folders-to-list), in the toggle at the end of that section).

1. Run a backup. Stop the containers that use the folder.
2. `sudo /opt/services/scripts/remove-encrypted-folder.sh <folder>` puts the files back as plain files ([turning it off](#turning-it-off)).
3. When the plain files are correct, delete the old encrypted files: `sudo rm -r <the .gocryptfs folder>`.
4. `sudo /opt/services/scripts/setup-encrypted-folder.sh <folder>` encrypts the folder again. It makes a new master key. Save it, with the settings it prints ([set up a folder](#set-up-a-folder)).
5. Run a backup. Snapshots from before keep the old conf and open only with the old passphrase and master key. Keep both until those snapshots expire.

### If gocryptfs.conf is lost

Per folder, easiest first:

1. **From a backup:** `restic restore latest --target <scratch> --include <the .gocryptfs folder>/gocryptfs.conf` ([backups.md](./backups.md)), put it back in the `.gocryptfs` folder, unlock as usual. It needs the passphrase, not the master key.
2. **From the master key:** `setup-encrypted-folder.sh` printed the folder's settings (`gocryptfs -info`) next to the master key. Recreate the conf with the same settings, in an empty folder, and copy the `gocryptfs.conf` it writes into the `.gocryptfs` folder. With the wrong option the mount works, but every read fails with an input/output error. Do not guess from today's CPU: the script chose the cipher from the CPU that created the folder.

   ```bash
   sudo gocryptfs -init -masterkey <key> <empty folder>            # the settings show AES-GCM (gocryptfs' default)
   sudo gocryptfs -init -xchacha -masterkey <key> <empty folder>   # the settings show XChaCha20Poly1305
   ```
3. **Whole `.gocryptfs` folder gone:** the encrypted files are gone, so there is nothing left to unlock. The backups hold your files in plain form (restic encrypts them with `vault_restic_password`), so restore from there:
   Set up a new encrypted folder at the same path ([how](#set-up-a-folder)): it gets a new master key, so save it. Then restore into it:

   ```bash
   restic restore latest --target <scratch>
   sudo rsync -aHAX <scratch>/<path of the folder>/ <the folder>/    # flags: ./glossary.md#commands
   ```

   This works only if the backup includes the folder. On a host with a local backup the deploy checks that every listed folder is in it, so it always does. On a host with only a cloud backup nothing checks: look in `restic_cloud_rules` and `restic_cloud_extra_rules` ([backups.md](./backups.md#what-is-backed-up-where)).

<details>
<summary>Not sure which cipher option was used</summary>

Try each on a scratch mount:

```bash
gocryptfs -ro -xchacha -masterkey=stdin <the .gocryptfs folder> <empty folder>   # then paste the master key and press Enter
```

- `-ro` opens it read-only, so a wrong guess cannot change anything. `-masterkey=stdin` takes the key from the keyboard, so it is not saved in your shell history.
- Drop `-xchacha` to try the other option. The wrong option still lists the file names, but reading a file fails (`sha256sum <a file>` prints an input/output error). The right one reads it.
- Unmount with `fusermount -u <empty folder>`.

</details>

## Turning it off

1. Stop the containers that use the folder (`docker stop <name>`; the script lists any still running).
2. Run the script in a terminal (`ssh -t <host>`, as in [Set up a folder](#set-up-a-folder)). It unlocks the folder, moves the files out, compares checksums, and puts them back in the folder as plain files:

   ```bash
   sudo /opt/services/scripts/remove-encrypted-folder.sh /mnt/data/photos
   ```

   The drive needs free space for the folder's size plus 2%, and the script checks it first. After a lost connection, run the same command again. If a checksum differs it deletes nothing. It keeps the encrypted files.
3. Remove the path from `encrypted_folders` and run `just deploy encryption,backup --limit <host>`. Start the containers.
4. When everything works, delete the encrypted files: `sudo rm -r /mnt/data/.photos.gocryptfs`.

The role removes the scripts when no folder remains, and gocryptfs stays installed. `just teardown <host>` (or `--tags encryption`) removes the scripts and the empty after-unlock folder, and never touches encrypted folders or your scripts. `-e remove_data=true` stops before it removes anything when the service's data folder is, or holds, a listed folder. Turn encryption off for that folder first.

## Containers and locked folders

Docker, SSH and Tailscale live on the root drive, so they run while folders are locked. A container sees what is at its mount when it starts.

| Container | While locked | After you unlock |
|---|---|---|
| Mounts the locked folder, or one above it | Starts and sees it empty; writes fail with "Operation not permitted" | Restarted |
| Mounts a folder inside it (`appdata/<service>`) | Never starts: Docker cannot create the folder (state `created`, or `exited` after a reboot) | Started |
| Mounts no listed folder, including your own `docker run` | Runs normally | Not touched |
| Stopped on purpose | Stays stopped | Stays stopped |
| Stopped by a lock | Stays stopped | Started |

`00-containers.sh` (in `after-unlock.d`) does the restarting, whatever a container's restart policy, and prints each name. `unlock.sh --status` lists the waiting containers without changing anything.

**Docker's own storage** (`docker_data_root`: images, layers, logs, named volumes) cannot be in a listed folder, because overlay2 does not run on FUSE. The deploy fails if you try. It holds public images and whatever a container writes outside a bind mount. The repo keeps service data in bind mounts (its one named volume is Immich's public model cache). So listing the data folders covers it. For a service of your own, use a bind mount for private data.

## What it protects

| Protects | Does not protect |
|---|---|
| A drive lost, stolen, sold or repaired, when the thief does not also have the root drive | A host that is running and unlocked |
| File contents and names | The number, depth, size (to 4 KiB) and modification time of files |
| | The root drive: it holds the restic password and the Tailscale and Cloudflare logins ([the Cloudflare token](./caddy-reference.md#web-addresses-and-https) can edit DNS and tunnels), so a thief with the whole host can open the backups |
| | Backup logs (they list every path) and service dumps, unless you list the dumps folder ([below](#dumps-and-backups)) |

The root-run scripts (`unlock.sh`, `alert.sh`) sit in `scripts_dir`, which the Ansible user owns: that user can replace them, so root and that user are one boundary on a host where the user has passwordless sudo.

After a theft of the whole host, revoke the Cloudflare API and tunnel tokens and remove the host from Tailscale. The thief can read the backups on the host's drives, and a new `vault_restic_password` does not lock an existing repository ([backups.md](./backups.md#what-is-backed-up-where)).

Use a long random passphrase from a password manager. It is the weak point, not the 256-bit cipher.


## Dumps and backups

- **Dumps and backup logins** are plain files:
  - the Immich, Gitea and Garage dumps in `service_dumps_dir` (default `<backup_work_dir>/service-dumps`, which sits on the backup drive with a local backup);
  - the restic password, `restic_password_file`;
  - the Drive login, `rclone_config_dir`.

  Anyone who holds the host or the backup drive can read the databases, open the local repository and use the Drive token. To lock them, point the three settings into a listed folder:

  ```yaml
  # host_vars/<host>/vars.yml
  restic_password_file: /mnt/data/appdata/backup-secrets/restic-password
  rclone_config_dir: /mnt/data/appdata/backup-secrets/rclone
  service_dumps_dir: /mnt/data/appdata/backup-secrets/service-dumps
  ```

  With the folder unlocked, move the logins before the deploy. The deploy writes a new `rclone.conf` from the vault where none exists, and rclone has refreshed the token in the old one.

  ```bash
  mkdir -m 700 /mnt/data/appdata/backup-secrets
  mv ~/.restic-password /mnt/data/appdata/backup-secrets/restic-password
  mv ~/.config/rclone /mnt/data/appdata/backup-secrets/rclone
  ```

  Then run `just deploy backup --limit <host>`. The old dumps folder can be deleted: the next backup writes fresh dumps. The backups skip the password file and the rclone folder wherever they are. The Cloudflare and Tailscale logins stay on the root drive.
- **Backups:** both scripts refuse to run while any listed folder stays locked. restic reads the folder through the mount (decrypted) and encrypts it with `vault_restic_password`. Every backup leaves out the ciphertext (it would be stored twice), but keeps each folder's `gocryptfs.conf`, so it restores with the data.
- **Check after the first backup:** `restic ls latest | grep gocryptfs.conf` prints one line per listed folder ([backups.md](./backups.md)).

## How it works

Each listed folder is a live decrypted view. The ciphertext sits beside it in a hidden `.<name>.gocryptfs` folder on the same drive.

<details>
<summary>Folders, scripts and cipher (what to know before changing anything)</summary>

Each entry in `encrypted_folders` is the path of one folder. The ciphertext sits beside it in a hidden folder (`encrypted_pairs` in `group_vars/all/derived.yml`). `/mnt/data/photos` is the decrypted view that `unlock.sh` mounts (services and backups use this path, so no data setting changes). `/mnt/data/.photos.gocryptfs` holds the encrypted files on the same filesystem.

- **Locked folder:** empty and marked immutable (`chattr +i`). A container or deploy that runs too early fails with "Operation not permitted" instead of filling the drive. It needs ext4, xfs or btrfs (elsewhere `unlock.sh` warns and mounts anyway). Root can remove the flag: a safety net, not a security boundary.
- **After-unlock scripts:** `unlock.sh` runs every `<name>.sh` in `after-unlock.d` (`encryption_hooks_dir`) as root, in name order. It gives each script the folders it just mounted as arguments. `00-containers.sh` ([above](#containers-and-locked-folders)) comes first. Add your own to start other software. A failing script does not stop the others. The unlock then exits with an error.
- **Cipher:** AES-GCM when the CPU has AES instructions, XChaCha20 when not (a Raspberry Pi 4). Both are 256-bit. gocryptfs sets it at creation and records it in the conf, so a folder opens on any CPU and a later change of the gocryptfs default does not affect it. The setup script checks that the new folder has the cipher named here, and stops if it does not. Another machine needs gocryptfs 2.2+ for XChaCha20 (on a Mac: gocryptfs and macFUSE). `gocryptfs -info <the .gocryptfs folder>` shows the cipher.

</details>

<details>
<summary>How the keys work (plaintext, master key, passphrase, <code>gocryptfs.conf</code>)</summary>

- **Plaintext / ciphertext.** Plaintext is your real file. Ciphertext is the scrambled version on disk. The `.gocryptfs` folder holds ciphertext. The listed folder is a live view of it, decrypted as you read and encrypted as you write.
- **Master key.** One random 32-byte key does all the encrypting. gocryptfs makes it once, and it never changes. You never type it.
- **Passphrase.** What you type. It only *locks* the master key, so changing it is instant: nothing is re-encrypted.
- **Salt and scrypt.** gocryptfs turns the passphrase into the lock key with scrypt. scrypt is slow on purpose, so each guess costs an attacker time. The salt stops an attacker from precomputing lock keys. Both are automatic.
- **`gocryptfs.conf`.** In each `.gocryptfs` folder: the master key locked under the passphrase, plus the salt, scrypt settings and cipher. It is not secret alone, but without it nothing opens.
- **Master key printout.** `setup-encrypted-folder.sh` prints the master key once. Keep it in a password manager: with it and the ciphertext, anyone can read the files.

```
passphrase + salt ──scrypt──▶ lock key
gocryptfs.conf: locked master key ──lock key──▶ master key (kept in RAM only)
.photos.gocryptfs (ciphertext) ◀──master key──▶ /mnt/data/photos (plaintext view)
```

Unlocking runs that once and mounts the folder. A wrong passphrase fails at the lock-key step. Locking (`umount`, or a reboot) drops the master key from RAM.

</details>

<details>
<summary>Unlock or create a folder by hand, without the scripts</summary>

`setup-encrypted-folder.sh` and `unlock.sh` run these commands and add checks: they pick the cipher for you and move existing files in.

Create (in a terminal: the passphrase prompt and the one-time master key need one):

```bash
sudo mkdir -p /mnt/data/photos                    # must be empty
sudo mkdir /mnt/data/.photos.gocryptfs            # the encrypted files, beside the folder
sudo chown --reference=/mnt/data/photos /mnt/data/.photos.gocryptfs
sudo chmod --reference=/mnt/data/photos /mnt/data/.photos.gocryptfs
sudo gocryptfs -init -xchacha /mnt/data/.photos.gocryptfs   # drop -xchacha if `grep -w aes /proc/cpuinfo` prints anything
```

`--reference=FILE` copies the owner or mode of FILE, so the mounted folder gets the owner you gave the plain one.

Unlock:

```bash
sudo chown <ansible user> /mnt/data/.photos.gocryptfs/gocryptfs.conf    # gocryptfs makes it root-only; the backups run as this user
sudo chattr +i /mnt/data/photos                                         # optional: nothing can be written into the empty folder while locked
sudo gocryptfs -allow_other /mnt/data/.photos.gocryptfs /mnt/data/photos # asks for the passphrase; -allow_other lets containers read it
sudo docker restart <the containers that use the folder>
```

Lock again with `sudo umount /mnt/data/photos`.

</details>
