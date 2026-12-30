# Drives

List a server's drives, and what each one is for, under `drives` in `config/host_vars/<server>/vars.yml`, and a deploy mounts them. If you mount them in another way, set `storage_enabled: false`, but still list them so that apps and backups find them. Settings: `just settings drive`. For damaged files and failing drives, see [drive-health.md](./drive-health.md).

## How it works

Each drive has a mount point, such as `/mnt/fast`, and one or more roles:

- **`fast`**: databases and small files that change often. An SSD is best.
- **`primary`**: large files, such as photos. Immich, Garage, Crafty and Copyparty need it.
- **`backup`**: the local backup.

An app's Compose file names a role, as in `${FAST}/appdata/<app>`, and the deploy fills in the mount point:

```
/mnt/fast/                 role fast
├─ appdata/<app>/          databases and settings
└─ stacks/<stack>/         stacks you make in Dockge
/mnt/primary/              role primary
├─ appdata/<app>/          large data, such as Immich's photos
└─ shared/                 your files in Copyparty
/mnt/backup/               role backup
├─ restic-repo/            the local backup
└─ stack-dumps/            database dumps
```

The drive with the OS is called the root drive. It holds `/opt/stacks` and Docker's images, and is not in the list.

A drive is mounted when something first opens a path on it. If the drive is missing, that fails after 30 seconds, so apps don't write to the root drive by mistake. There are two exceptions: a drive that you added [since the last reboot](#prepare-a-drive), and one that is plugged in but [too damaged to mount](./drive-health.md#a-drive-will-not-mount).

## Write the `drives` list

| Field | Meaning |
|---|---|
| `mount` | Where to mount the drive. |
| `uuid` | The ID of the drive's filesystem, which `sudo blkid` shows. Without it, the entry is an ordinary folder on the root drive. |
| `fstype` | The drive's format, `btrfs` or `ext4` ([which to choose](./drive-health.md#choose-btrfs-or-ext4)). Required with a `uuid`. |
| `roles` | Any of `fast`, `primary` and `backup`. A drive with none is only mounted. |
| `options` | Extra mount options. The deploy already adds those that mount the drive on first use and let the server start without it. |

One drive can have several roles, but each role can be on only one drive.

### Examples

An SSD for everything, and a second drive for the backup:

```yaml
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data,   fstype: btrfs, roles: [fast, primary] }
  - { uuid: "2222-BBBB", mount: /mnt/backup, fstype: ext4,  roles: [backup] }
```

A single drive can have all three roles. If it fails you lose both the data and the backup, so turn on the [cloud backup](./backups.md) as well.

Without an extra drive, use a folder on the root drive:

```yaml
drives:
  - { mount: /srv/data, roles: [fast, primary] }
```

It can't have the role `backup`. Avoid this if your root drive is an SD card, because databases wear it out.

## Prepare a drive

Do this on the server. **Formatting erases the drive.** `sdX` stands for the drive's name and `sdX1` for its first partition. On an NVMe drive these are `nvme0n1` and `nvme0n1p1`.

1. Find the drive. Compare the model and serial number with its label, because names such as `sdc` can change when you plug drives in again.

   ```bash
   lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE
   ```

2. If the drive is used, mount it and look for files you want to keep, then [vet it](./drive-health.md#vet-a-used-drive).
3. Create one partition and format it, as btrfs or as ext4.

   ```bash
   sudo apt install parted                                     # needed once
   sudo wipefs -a /dev/sdX1                                    # remove the old filesystem; skip this if there is no partition
   sudo parted -s /dev/sdX mklabel gpt mkpart data 1MiB 100%   # one partition over the whole drive
   ```

   ```bash
   sudo apt install btrfs-progs            # btrfs: needed once
   sudo mkfs.btrfs -L <label> /dev/sdX1
   ```

   ```bash
   sudo mkfs.ext4 -L <label> -m 0 /dev/sdX1   # ext4; -m 0: keep no space reserved for root
   ```

4. Read the UUID, which goes in the `drives` list.

   ```bash
   sudo blkid /dev/sdX1
   ```

Reboot the server once after the deploy that adds the drive to `drives`, and [unlock](./encryption.md#unlock-after-a-boot) its encrypted folders if it has any. Until then, apps can write to the root drive when the new drive is missing.

If `usb_automount_enabled` is on, the server may mount the drive by itself as soon as it is formatted. [Stop that mount](#mount-plugged-in-usb-drives) after the deploy.

## Add or replace a drive

These steps move data to a new drive. If the old one no longer works, [replace a lost drive](./recover.md#3-replace-a-lost-drive) instead.

1. [Prepare the drive](#prepare-a-drive), and add it to `drives` with a mount point of its own. Don't move any role to it yet.
2. Mount it.

   ```bash
   just deploy storage --limit pinas
   ```

3. Stop the apps that use the data, with `docker compose down` in their folders under `/opt/stacks`, and stop your Dockge stacks on Dockge's page. A database that is copied while it runs is damaged.

   If you move the local backup, also run `sudo systemctl stop backup-local.timer backup-check.timer`. They start again when you deploy everything in step 5.
4. If the data is in an encrypted folder, first [set up an encrypted folder](./encryption.md#set-up-a-folder) on the new drive, or the copy is not encrypted. Then [copy the data](#copy-a-folder-between-drives).
5. Move the role to the new drive in `drives`, and change any other path in `config/` that names the old mount point. Then deploy, and recreate every container so that it uses the new place.

   ```bash
   just deploy '' --limit pinas -e docker_recreate=always
   ```

6. Start your Dockge stacks again. If their Compose files name the old mount point, change that first.
7. Check that the apps work and that a backup has run, then delete the old copy.

## Retire a drive

1. [Move its data and roles](#add-or-replace-a-drive) to another drive. **If the other drive is already in `drives`, skip steps 1 and 2 of that section,** because step 1 erases the drive.
2. Remove its entry from `drives` and deploy.
3. A deploy never removes a mount, so on the server [detach the drive](#detach-a-drive), delete its line from `/etc/fstab` and run `sudo systemctl daemon-reload`.

If it was the server's last btrfs drive, also set `BTRFS_SCRUB_MOUNTPOINTS=""` and `BTRFS_DEFRAG_PERIOD="none"` in `/etc/default/btrfsmaintenance`, then run `sudo systemctl restart btrfsmaintenance-refresh`.

## Detach a drive

Do this before you unplug or format a drive. The example is `/mnt/backup`, whose systemd units are called `mnt-backup`. For another mount point, `systemd-escape -p <mount>` prints the name.

1. Stop everything that uses the drive:

   - **Apps with a folder on it:** run `docker compose down` in the app's folder under `/opt/stacks`. If the folder of a Dockge stack is gone, stop its containers with `docker stop <name>`.
   - **The `backups` page,** if you run it: stop it for any drive, because it uses all of them.
   - **A backup:** none may be running, so `pgrep -a restic` must print nothing.
   - **Docker,** if [its storage](#move-dockers-storage) is on the drive: after the apps, run `sudo systemctl stop docker.service docker.socket containerd.service`.
   - **[Encrypted folders](./encryption.md) on it:** once their apps are stopped, unmount each unlocked folder, for example with `sudo umount /mnt/primary/appdata`.

2. Unmount it. `umount` alone is not enough, because the next program that opens the drive mounts it again.

   ```bash
   sudo systemctl stop mnt-backup.automount mnt-backup.mount
   ```

   If the drive has failed or is already unplugged and this gives an error, also run `sudo umount -l /mnt/backup`, which removes the mount even though the drive can't be reached.

3. Check that nothing still uses it. Both commands print nothing when it is free.

   ```bash
   findmnt /mnt/backup
   sudo grep -l sdX1 /proc/*/mountinfo   # processes that still see the drive
   ```

   If the second prints a line such as `/proc/1234/mountinfo`, `ps -fp 1234` shows the program, usually an app that you haven't stopped yet.

4. To unplug the drive, switch it off first.

   ```bash
   sudo apt install udisks2               # needed once, for the last command
   sync                                   # write out what is still in memory
   sudo udisksctl power-off -b /dev/sdX   # -b: the whole drive, not a partition
   ```

To use the drive again, plug it in and run `sudo systemctl start mnt-backup.automount`. Unlock its encrypted folders with `just unlock pinas`, then start the apps with `docker compose up -d`.

## Copy a folder between drives

```bash
sudo rsync -aHAX --progress /mnt/old/photos/ /mnt/new/photos/
# -a           keep owner, permissions, dates and symbolic links
# -H -A -X     also keep hard links, access lists and extended attributes
# trailing /   copy what is inside the folder (without it you get /mnt/new/photos/photos)
```

If it stops, run it again. It copies only what is missing or changed.

Before you delete the original, check the copy. This prints the files that differ, so no output means that the copy is complete:

```bash
sudo rsync -aHAXc --dry-run --itemize-changes /mnt/old/photos/ /mnt/new/photos/
# -c: compare the contents; --dry-run: copy nothing; --itemize-changes: print each difference
```

## Move an app's data

This example moves Immich's photos on one server.

1. Change the volume in the app's Compose file, but don't deploy yet. The [local backup must cover](./backups.md#choose-what-is-backed-up) the new path.

   ```yaml
   # config/stacks/immich/compose.pinas.yml
   services:
     immich_server:
       volumes:
         - /mnt/primary/photos:/data   # replaces the volume with the same path inside the container, /data
   ```

2. On the server, run `docker compose down` in `/opt/stacks/immich` and [copy the data](#copy-a-folder-between-drives).
3. Run `just deploy immich --limit pinas`. Check that the app works, then delete the old copy.

## Move an ext4 drive to btrfs

If you have a new drive to use instead, format that one as btrfs and [move the data to it](#add-or-replace-a-drive). To keep using the same drive, you copy its files elsewhere and back:

1. Stop the backups, so that none saves the drive while it is empty or half filled. The deploy in step 6 starts them again.

   ```bash
   sudo systemctl stop backup-local.timer backup-cloud.timer backup-check.timer   # a timer that is "not loaded" is fine
   sudo rm -f /opt/stacks/scripts/after-unlock.d/50-backups.sh                    # it starts a backup after an unlock
   ```

2. Stop the apps that use it, then [copy everything](#copy-a-folder-between-drives) to a drive with enough space, hidden folders included. If the drive has an [encrypted folder](./encryption.md), lock it with `just lock pinas` before you copy. The copy of its hidden `.gocryptfs` folder then has the files. **[Check the copy](#copy-a-folder-between-drives) now,** while the old drive is still mounted: later the check finds an empty folder and reports nothing.
3. Unmount the drive ([detach it](#detach-a-drive), steps 1 to 3).
4. Format the drive with its old UUID. **This erases the drive.**

   ```bash
   sudo apt install btrfs-progs                        # needed once
   sudo wipefs -a /dev/sdX1                            # remove the old filesystem, or mkfs may refuse its UUID
   sudo mkfs.btrfs -L <label> -U <uuid> /dev/sdX1      # -U: the UUID the drive has in `drives`
   ```

5. Set `fstype: btrfs` in its `drives` entry and mount it with `just deploy storage --limit pinas`.
6. Copy everything back. Unlock the encrypted folders, if you have any, with `just unlock pinas`. Then start the apps with `just deploy '' --limit pinas -e docker_recreate=always`.
7. Reboot the server once, and run `just unlock pinas` if you use encrypted folders. Until then, apps can write to the root drive if this drive is missing.

If no other drive has enough space, use the local backup as the copy, and follow [Replace a lost drive](./recover.md#3-replace-a-lost-drive).

Don't use `btrfs-convert`, because deleted files can [keep using space](#free-space-on-a-drive-converted-with-btrfs-convert) afterwards.

## Move Docker's storage

To free space on the root drive, you can keep Docker's images on another drive. A deploy downloads them again. Docker then won't start while that drive is missing.

**Named volumes stay behind.** The apps that come with this repo have only caches in them, but your own apps or Dockge stacks may keep data there. `docker volume ls` lists them. Before you start, stop those apps, copy the data into a folder on a data drive, and mount that folder in the app's Compose file in place of the volume. Otherwise the app starts with an empty volume.

1. Add the drive to `drives` and run `just deploy storage --limit pinas`.
2. Set `docker_options` in the server's `vars.yml`. Your value replaces the whole default, so keep the other lines (`just settings docker_options` shows them):

   ```yaml
   docker_options:
     data-root: /mnt/data/docker-root
     log-driver: json-file
     log-opts: {max-size: "10m", max-file: "3"}
     default-address-pools:
       - {base: 172.16.0.0/12, size: 24}
   ```

3. On the server, stop Docker and tell containerd about the new place. If `/etc/containerd/config.toml` already has a line that starts with `root =`, change that line instead.

   ```bash
   sudo systemctl stop docker.service docker.socket containerd.service
   sudo sed -i '1i root = "/mnt/data/docker-root/containerd"' /etc/containerd/config.toml   # 1i: insert as the first line
   ```

4. Start Docker with the new settings, then deploy everything.

   ```bash
   just deploy base --limit pinas                           # on your laptop
   sudo systemctl start containerd.service docker.service   # on the server
   just deploy '' --limit pinas                             # on your laptop
   ```

5. Start your Dockge stacks and the projects you run by hand, because the deploy doesn't. When everything works, delete what is inside `/var/lib/docker` and `/var/lib/containerd`.

To go back to the root drive:

1. If your own apps keep data in named volumes (`docker volume ls`), stop those apps, copy the data into a folder on a data drive, and mount that folder in the app's Compose file in place of the volume. Otherwise the app starts in step 3 with an empty or an old volume, and **step 4 deletes the data**.
2. Stop Docker on the server, and remove the line that you added for containerd:

   ```bash
   sudo systemctl stop docker.service docker.socket containerd.service
   sudo sed -i '/^root = "\/mnt\/data\/docker-root/d' /etc/containerd/config.toml   # /.../d: delete the line that starts with this
   ```

3. Remove `docker_options` from the server's `vars.yml`, then start Docker with the old settings and deploy everything:

   ```bash
   just deploy base --limit pinas                           # on your laptop
   sudo systemctl start containerd.service docker.service   # on the server
   just deploy '' --limit pinas                             # on your laptop
   ```

4. Start your Dockge stacks and the projects you run by hand. When all apps work, delete `/mnt/data/docker-root`, or the backup will include it. **Don't delete anything in `/var/lib/docker` or `/var/lib/containerd` this time,** because Docker uses them again.

## Mount plugged-in USB drives

Set `usb_automount_enabled: true` and run `just deploy storage,copyparty`. The server then mounts any USB drive or memory card that you plug in, and Copyparty shows it under `/drives` to everyone in its `"*"` entry. To let in others, use `copyparty_drives_access`.

- The drives are read-only unless you also set `usb_automount_writable_enabled: true`.
- Save files inside a drive's folder. `/drives` itself is in memory, and a file saved there is lost at the next reboot.
- Drives listed in `drives` are left out. If one appears under `/drives` anyway, its `uuid` in `drives` is wrong.
- Leave this off on a server with a desktop, which already mounts USB drives by itself.

Before you unplug a writable drive, stop its mount, or files on it can be damaged. Then switch it off:

```bash
systemctl list-units 'run-media-*'                     # find the name of its mount
sudo systemctl stop 'run-media-system-<label>.mount'
sudo apt install udisks2                               # needed once, for the last command
sudo udisksctl power-off -b /dev/sdX                   # -b: the whole drive, not a partition; lsblk shows its name
```

## Free space on a drive converted with btrfs-convert

On such a drive, deleted and changed files can keep using their old space. This frees it. It takes hours, and needs as much free space as the largest file plus a few GB.

```bash
# -r: every file in it; -czstd: compress, which also rewrites the shared pieces; -f: finish each file before the next
sudo btrfs filesystem defragment -r -czstd -f <mount>
```

## Limits

- Docker's storage can't be in an [encrypted folder](./encryption.md). The deploy refuses it.
- Never run `docker volume prune -a`. It also deletes the volumes of apps that are only stopped.

## If it breaks

### Paths on a drive hang for 30 seconds, then fail with `No such device`

The drive is missing. Plug it in, unlock its encrypted folders with `just unlock pinas` if it has any, then start the apps that stopped with `just deploy '' --limit pinas`. If the drive is dead, [replace it](./recover.md#3-replace-a-lost-drive).

### Every access to a drive returns an I/O error

The drive was unplugged while something was using it, and the running apps still hold the dead mount. Plug the drive in and reboot. Then run `just unlock pinas` if you use encrypted folders.

If the drive has no encrypted folder, you can avoid the reboot by removing the old mount and recreating the apps:

```bash
sudo umount -l <mount>                                   # on the server; -l: remove it now, even though it is in use
just deploy '' --limit pinas -e docker_recreate=always   # on the laptop
```

If the error comes back, the drive may be failing. See [drive-health.md](./drive-health.md#check-a-hosts-drives).

### A drive drops out, or its writes time out and it turns read-only

If `sudo dmesg` shows `ASC=0x4 ASCQ=0x1` and `timing out command`, a hard drive that takes its power from USB is probably not getting enough. Connect it through a USB hub with its own power supply.

This is common on a Raspberry Pi. On a Pi 5, also use a 5 A power supply, because with a weaker one its USB ports supply much less. `vcgencmd get_throttled` does not show this problem.

### `No space left on device` while `df` shows free space

An ext4 drive normally keeps 5% of its space for root. The steps in [Prepare a drive](#prepare-a-drive) turn that off, but a drive that you formatted in another way still has it. Lower it once, on the server:

```bash
sudo tune2fs -m 1 /dev/disk/by-uuid/<uuid>   # -m 1: keep 1% for root
```

On a btrfs drive, see [how to read its free space](./drive-health.md#choose-btrfs-or-ext4).
