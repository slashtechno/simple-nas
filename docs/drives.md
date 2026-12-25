# Drives

You list a server's drives, and what each one is for, under `drives` in `config/host_vars/<server>/vars.yml`. A deploy then mounts them. If you mount them in another way, set `storage_enabled: false`, but still list them so that apps and backups find them. Settings: `just settings drive`. For damaged files and failing drives, see [drive-health.md](./drive-health.md).

## How it works

Each drive in the list has a mount point, such as `/mnt/fast`, and one or more roles. A role says what the drive is for:

- **`fast`**: databases and small files that change often. An SSD is best.
- **`primary`**: large files, such as photos.
- **`backup`**: the local backup.

Apps ask for a role and not for a drive. An app's Compose file says `${FAST}/appdata/<app>`, and the deploy fills in the mount point.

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

The drive with the OS is called the root drive, and is not in the list. It holds `/opt/stacks`, with the Compose files, and Docker's images.

A drive is mounted when something first opens a path on it. If the drive is missing, that fails after 30 seconds, so apps don't write to the root drive by mistake. The exception is a drive that is plugged in but [too damaged to mount](./drive-health.md#a-drive-will-not-mount).

## Write the `drives` list

| Field | Meaning |
|---|---|
| `mount` | Where the drive is mounted. |
| `uuid` | The ID of the drive's filesystem, which `sudo blkid` shows. Without it, the entry is an ordinary folder on the root drive. |
| `fstype` | `btrfs` or `ext4`, whichever the drive was formatted with ([which to choose](./drive-health.md#choose-btrfs-or-ext4)). Required with a `uuid`. |
| `roles` | Any of `fast`, `primary` and `backup`. A drive with none is only mounted. |
| `options` | Extra mount options. The deploy adds the ones that mount the drive on first use and let the server start without it. |

One drive can have several roles, but each role can be on only one drive.

### Examples

An SSD for everything, and a second drive for the backup:

```yaml
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data,   fstype: btrfs, roles: [fast, primary] }
  - { uuid: "2222-BBBB", mount: /mnt/backup, fstype: ext4,  roles: [backup] }
```

A single drive can have the role `backup` too. If it fails you lose both the data and the backup, so turn on the [cloud backup](./backups.md) as well.

Without any extra drive, use a folder on the root drive: `{ mount: /srv/data, roles: [fast, primary] }`. It can't have the role `backup`. Databases wear out an SD card, so avoid this if your root drive is one.

Immich, Garage, Crafty and Copyparty need a drive with the role `primary`.

## Prepare a drive

Do this on the server for a new drive. **Formatting erases it.** `sdX` stands for the drive's name, and `sdX1` for the first partition on it. On an NVMe drive these are `nvme0n1` and `nvme0n1p1`.

1. Find the drive. Names such as `sdc` can change when you plug drives in again, so compare the model and serial number with the drive's label.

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

4. Read the UUID for the `drives` list.

   ```bash
   sudo blkid /dev/sdX1
   ```

If `usb_automount_enabled` is on, the server may mount the new drive by itself as soon as it is formatted. [Stop that mount](#mount-plugged-in-usb-drives) after the deploy that adds the drive.

## Add or replace a drive

These steps move data to the new drive. If the old drive no longer works, follow [Replace a lost drive](./recover.md#3-replace-a-lost-drive) instead.

1. [Prepare the drive](#prepare-a-drive), and add it to `drives` with a mount point of its own. Don't move any role to it yet.
2. Mount it.

   ```bash
   just deploy storage --limit pinas
   ```

3. Stop the apps that use the data, with `docker compose down` in their folders under `/opt/stacks`, and stop your Dockge stacks on Dockge's page. A database that is copied while it runs is damaged.

   If you move the local backup, also run `sudo systemctl stop backup-local.timer backup-check.timer`. The deploy in step 5 starts them again.
4. [Copy the data](#copy-a-folder-between-drives). If it is in an encrypted folder, first [set up an encrypted folder](./encryption.md#set-up-a-folder) on the new drive, or the copy is not encrypted.
5. Move the role to the new drive in `drives`, and change any other path in `config/` that names the old mount point. Then deploy. This recreates every container, so that it uses the new place.

   ```bash
   just deploy '' --limit pinas -e docker_recreate=always
   ```

6. Start your Dockge stacks again. If their Compose files name the old mount point, change that first.
7. Check that the apps work and that a backup has run, then delete the old copy.

## Retire a drive

Move its data and roles away first. Then remove its entry from `drives` and deploy. A deploy never removes a mount, so [detach the drive](#detach-a-drive) and delete its line from `/etc/fstab` on the server yourself. Then run `sudo systemctl daemon-reload`.

If it was the server's last btrfs drive, also set `BTRFS_SCRUB_MOUNTPOINTS=""` and `BTRFS_DEFRAG_PERIOD="none"` in `/etc/default/btrfsmaintenance`, then run `sudo systemctl restart btrfsmaintenance-refresh`.

## Detach a drive

Do this before you unplug or format a drive. The example is `/mnt/backup`. In the names of its systemd units, each `/` becomes a `-`, which gives `mnt-backup`. If the mount point has a `-` or another special character in it, `systemd-escape -p <mount>` prints the name to use.

1. Stop everything that uses the drive. For each app with a folder on it, run `docker compose down` in the app's folder under `/opt/stacks`. If you run the `backups` page, stop it for any drive, because it uses all of them. If the folder of a Dockge stack is gone, stop its containers with `docker stop <name>`. If [Docker's storage](#move-dockers-storage) is on the drive, stop Docker itself after that, with `sudo systemctl stop docker.service docker.socket containerd.service`. No backup may be running (`pgrep -a restic` prints nothing).

   If the drive has an [encrypted folder](./encryption.md), unmount that too, once its apps are stopped:

   ```bash
   sudo umount /mnt/primary/appdata   # the unlocked folder
   ```
2. Unmount it. `umount` alone is not enough, because the drive would be mounted again as soon as something opens it.

   ```bash
   sudo systemctl stop mnt-backup.automount mnt-backup.mount
   ```

   If the drive has failed or is already unplugged and this gives an error, also run `sudo umount -l /mnt/backup`, which removes the mount even though it can't be reached.

3. Check that nothing still uses it. Both commands print nothing when it is free.

   ```bash
   findmnt /mnt/backup
   sudo grep -l sdX1 /proc/*/mountinfo   # processes that still see the drive
   ```

   If the second prints a line such as `/proc/1234/mountinfo`, `ps -fp 1234` shows which program that is. It is usually an app that you haven't stopped yet.

4. To unplug the drive, switch it off first.

   ```bash
   sync                                   # write out what is still in memory
   sudo udisksctl power-off -b /dev/sdX   # -b: the whole drive, not a partition
   ```

To use the drive again, plug it in, run `sudo systemctl start mnt-backup.automount`, unlock its encrypted folders with `just unlock pinas`, and start the apps with `docker compose up -d`.

## Copy a folder between drives

```bash
sudo rsync -aHAX --progress /mnt/old/photos/ /mnt/new/photos/
# -a           keep owner, permissions, dates and symbolic links
# -H -A -X     also keep hard links, access lists and extended attributes
# trailing /   copy what is inside the folder (without it you get /mnt/new/photos/photos)
```

If it stops, run it again. It copies only what is missing or changed.

Before you delete the original, check the copy. This reads every file on both sides and changes nothing. It prints the files that differ, so no output means that the copy is complete:

```bash
sudo rsync -aHAXc --dry-run --itemize-changes /mnt/old/photos/ /mnt/new/photos/
# -c: compare the contents; --dry-run: copy nothing; --itemize-changes: print each difference
```

## Move an app's data

Change the volume in the app's Compose file. For example, for Immich's photos on one server:

```yaml
# config/stacks/immich/compose.pinas.yml
services:
  immich_server:
    volumes:
      - /mnt/primary/photos:/data   # replaces the volume with the same path inside the container, /data
```

1. Write the new path as above, but don't deploy yet. The [local backup must cover it](./backups.md#choose-what-is-backed-up).
2. On the server, run `docker compose down` in `/opt/stacks/immich` and [copy the data](#copy-a-folder-between-drives).
3. Run `just deploy immich --limit pinas`. Check that the app works, then delete the old copy.

## Move an ext4 drive to btrfs

If you have a second drive, format that one as btrfs and [move the data to it](#add-or-replace-a-drive). To keep using the same drive:

1. Stop the backup timers on the server, so that no backup saves the drive while it is empty or half filled. The deploy in step 6 puts back everything you stop here.

   ```bash
   sudo systemctl stop backup-local.timer backup-cloud.timer backup-check.timer   # leave out the ones you don't have
   sudo rm -f /opt/stacks/scripts/after-unlock.d/50-backups.sh                    # with encrypted folders: starts a skipped backup after an unlock
   ```

2. Stop the apps that use it, then [copy everything](#copy-a-folder-between-drives) to a drive with enough space, hidden folders included. If the drive has an [encrypted folder](./encryption.md), lock it with `just lock pinas` before you copy. The copy of its hidden `.gocryptfs` folder then has the files.
3. Unmount the drive ([detach it](#detach-a-drive), steps 1 to 3).
4. Format the drive with its old UUID. **This erases the drive,** so first [check the copy](#copy-a-folder-between-drives).

   ```bash
   sudo apt install btrfs-progs                        # needed once
   sudo wipefs -a /dev/sdX1                            # remove the old filesystem, or mkfs may refuse its UUID
   sudo mkfs.btrfs -L <label> -U <uuid> /dev/sdX1      # -U: the UUID the drive has in `drives`
   ```

5. Set `fstype: btrfs` in its `drives` entry and mount it with `just deploy storage --limit pinas`.
6. Copy everything back. Unlock the encrypted folders, if you have any, with `just unlock pinas`. Then start the apps with `just deploy '' --limit pinas -e docker_recreate=always`.

If you have no other drive with enough space, use the local backup as the copy, and follow [Replace a lost drive](./recover.md#3-replace-a-lost-drive).

Don't use `btrfs-convert`. On a drive converted with it, deleted and changed files can keep using their old space. If you have such a drive, this frees the space. It takes hours, and needs as much free space as the largest file plus a few GB:

```bash
# -r: every file in it; -czstd: compress, which also rewrites the shared pieces; -f: finish each file before the next
sudo btrfs filesystem defragment -r -czstd -f <mount>
```

## Set an ext4 drive's reserved space

ext4 normally keeps 5% of a drive for root. An app can then get `No space left on device` while `df` still shows free space. A drive that you [prepared as above](#prepare-a-drive) doesn't have this. For any other, change it once. The drive remembers it.

```bash
sudo tune2fs -m 1 /dev/disk/by-uuid/<uuid>   # -m 1: keep 1% for root
```

## Move Docker's storage

Docker keeps its images on the root drive. If they take too much space, you can move them to another drive. Images don't have to be copied, because a deploy downloads them again. Docker then won't start while that drive is missing.

**Named volumes stay behind.** Docker keeps them in the same place. The apps that come with this repo have only caches in them, but one of your own apps or Dockge stacks may keep data there. `docker volume ls` lists them. Copy that data into a folder on a data drive before you start.

1. Add the drive to `drives` and run `just deploy storage --limit pinas`.
2. Set `docker_options` in the server's `vars.yml`. Your value replaces the default as a whole, so keep the other lines (`just settings docker_options` shows them):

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

5. Start your Dockge stacks and the projects you run by hand again, because the deploy doesn't. When everything works, delete what is inside `/var/lib/docker` and `/var/lib/containerd`.

To go back, remove `docker_options` from `vars.yml` and the `root =` line from `config.toml`, and repeat steps 3 and 4 without the `sed` line. When all apps work, delete `/mnt/data/docker-root`, or the backup will include it. Don't delete anything in `/var/lib/docker` or `/var/lib/containerd`, because Docker is using them again.

## Mount plugged-in USB drives

A server can mount any USB drive or memory card that you plug in, and show it in Copyparty under `/drives`. Set `usb_automount_enabled: true`, then run `just deploy storage,copyparty`. Everyone in Copyparty's `"*"` entry can see the drives. To let in others, use `copyparty_drives_access`.

- The drives are read-only unless you also set `usb_automount_writable_enabled: true`.
- Save files inside a drive's folder. `/drives` itself is in memory, and a file saved there is lost at the next reboot.
- A drive that is listed in `drives` is left out. If one of those appears under `/drives`, its `uuid` in `drives` is wrong.
- Leave this off on a server with a desktop, which already mounts USB drives by itself.

Before you unplug a writable drive, stop its mount, or files on it can be damaged. Then switch it off as in step 4 of [Detach a drive](#detach-a-drive).

```bash
systemctl list-units 'run-media-*'                     # find its name
sudo systemctl stop 'run-media-system-<label>.mount'
```

## Limits

- Reboot once after the first deploy that adds a drive. The protection against writing to the root drive while a drive is missing starts at boot.
- Docker's storage can't be in an [encrypted folder](./encryption.md), because Docker does not run on that kind of filesystem. The deploy refuses it.
- Never run `docker volume prune -a`. It also deletes the volumes of apps that are only stopped.

## If it breaks

### Paths on a drive hang for 30 seconds, then fail with `No such device`

The drive is missing. Plug it in, unlock its encrypted folders with `just unlock pinas` if it has any, then run `just deploy '' --limit pinas` to start the apps that stopped. If the drive is dead, [replace it](./recover.md#3-replace-a-lost-drive).

### Every access to a drive returns an I/O error

The drive was unplugged while something was using it. The apps that were running still hold the old, dead mount. Plug the drive in and reboot, which is the simplest way to clear it. Then run `just unlock pinas` if you use encrypted folders.

If the drive has no encrypted folder, you can do it without a reboot. Remove the old mount, and recreate the apps so that they open the drive again:

```bash
sudo umount -l <mount>                                   # on the server; -l: remove it now, even though it is in use
just deploy '' --limit pinas -e docker_recreate=always   # on the laptop
```

If the error comes back, the drive may be failing. See [drive-health.md](./drive-health.md#check-a-hosts-drives).

### A backup job's log says the backup drive `is not a mounted filesystem`

The backup drive is missing. The apps keep running, but no backup is made. Plug the drive in, and the next backup mounts it. To test it now:

```bash
mountpoint /mnt/backup/.                # the /. at the end opens the drive, which mounts it
systemctl status mnt-backup.automount   # "active (waiting)" is normal until something opens the drive
```

### A drive drops out, or its writes time out and it turns read-only

A hard drive that takes its power from USB may not get enough. `sudo dmesg` then shows `ASC=0x4 ASCQ=0x1` and `timing out command`. This is common on a Raspberry Pi: all USB ports of a Pi 4 together supply 1.2 A, and those of a Pi 5 supply 1.6 A, or only 0.6 A without a 5 A power supply. Connect the drive through a USB hub with its own power supply. `vcgencmd get_throttled` does not show this problem.
