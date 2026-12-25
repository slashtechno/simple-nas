# Drives

The `drives` list in `config/host_vars/<host>/vars.yml` names a host's data drives and what each holds; the `storage` role mounts them. Switch: `storage_enabled`, off for a host that mounts its drives another way; the backup then checks only the entries with a `uuid` are mounted. Settings: `just settings dir` lists every path. Needs: nothing. Finding a failing drive is in [drive-health.md](./drive-health.md).

## How it works

A `drives` entry is a mount point, the drive's UUID and the roles the drive fills. No stack names a drive: each data path defaults to a folder on the drive that has a role, so moving a role to another drive moves every default path with it.

```
/mnt/fast/                 role fast: small, busy data
├─ appdata/<app>/          databases and configs
├─ stacks/<stack>/         your Dockge stacks
└─ restic-cache/
/mnt/primary/              role primary: bulk data
├─ appdata/<app>/          Immich's photos, Garage's blocks, Crafty's servers
└─ shared/                 copyparty_shared_dir: your files in Copyparty
/mnt/backup/               role backup
├─ restic-repo/            the local backup
└─ stack-dumps/            database dumps
/opt/stacks/<stack>/       root drive: the compose.yml and .env each deploy writes
/var/lib/docker/           root drive: Docker's images and layers
```

Each drive mounts on first access (a systemd automount). With the drive missing, that access fails after 30 seconds and nothing is written under the mount point. A filesystem too damaged to mount is the exception: systemd gives up and leaves a plain folder, and a container that starts then writes to the root drive ([the fix](./drive-health.md#a-drive-will-not-mount)).

Containers keep their data in bind mounts on these drives, where the backup reads it. A container keeps the mount it was created with ([deploy.md](./deploy.md#recreate-containers)), so every move of data is the same four steps: stop the containers (a database copied while running is corrupt), copy, point the `drives` entry or the app's mount at the new place, recreate the containers. The tasks below give what differs.

## Write the `drives` list

| Field | Meaning |
|---|---|
| `mount` | The mount point (required) |
| `uuid` | The ID written when the drive was formatted. `/dev/sdb1` changes with plug order; the UUID changes only on a reformat. Without it the entry is a folder on the root drive |
| `fstype` | The filesystem the drive was formatted with, `btrfs` or `ext4` (required with a `uuid`; [which to pick](./drive-health.md#choose-btrfs-or-ext4)) |
| `options` | Mount options, `defaults` unless set |
| `roles` | Any of `fast`, `primary`, `backup`. None: the drive is only mounted |

One drive can hold several roles; with `fast` and `primary` on one drive the two `appdata` folders are one folder. The deploy fails on a role claimed by two drives, an unknown role, or a stack that needs a role no drive has. The root drive (the one the OS boots from) is not listed.

### Examples

One drive for apps and backups. A backup on the drive that holds the data is lost with it, so add the cloud backup ([backups.md](./backups.md)). Without `primary`, Immich, Garage, Crafty and Copyparty cannot run.

```yaml
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data, fstype: btrfs, roles: [fast, backup] }
```

An SSD for apps and files, and a backup drive. A bulk drive of its own would take `primary` from the first entry.

```yaml
drives:
  - { uuid: "...", mount: /mnt/data,   fstype: btrfs, roles: [fast, primary] }
  - { uuid: "...", mount: /mnt/backup, fstype: ext4,  roles: [backup] }
```

An entry without `uuid`, such as `{ mount: /srv/data, roles: [fast, primary] }`, is a folder on the root drive. One root drive failure then loses the OS and the data together, and a database wears out an SD card. The deploy refuses the `backup` role on such an entry.

## Prepare a drive

For a drive new to the host, before it goes in `drives`. Run on the host.

1. Identify it. Letters such as `sdc` change when you replug drives, so check the model and serial against the drive's label.

   ```bash
   lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE   # every drive, with model and serial
   ```

2. [Vet a used drive](./drive-health.md#vet-a-used-drive).
3. Partition and format. This wipes the drive, so mount a second-hand one read-only first if it may hold files you want.

   ```bash
   sudo wipefs -a /dev/sdX1                                    # erase the old filesystem's signature; skip if no partition
   sudo parted -s /dev/sdX mklabel gpt mkpart data 1MiB 100%   # one partition over the whole drive
   sudo apt install btrfs-progs                                # once, for mkfs.btrfs
   sudo mkfs.btrfs -L <label> /dev/sdX1                        # btrfs (set fstype: btrfs); or, for ext4:
   sudo mkfs.ext4 -L <label> -m 0 /dev/sdX1                    # -m 0: no share kept for root
   ```

4. Read the UUID for the `drives` entry.

   ```bash
   sudo blkid /dev/sdX1   # lsblk can lag behind a fresh format
   ```

With `usb_automount_enabled`, the host may mount the new filesystem as a [plugged-in drive](#mount-plugged-in-usb-drives) first. After the deploy that adds it to fstab, stop that mount as shown there.

## Add or replace a drive

1. [Prepare the drive](#prepare-a-drive). Add its `drives` entry, or point an existing entry at the new `uuid`. If it takes the old drive's mount point, [detach the old drive](#detach-a-drive) first.
2. Mount it. Run no full deploy until the copy is done: the stacks would start on the empty drive.

   ```bash
   just deploy storage --limit pinas   # only the storage role, only this host
   ```

3. Stop the containers that use the data and [copy it](#copy-a-folder-between-drives). If the old drive died, [restore from a backup](./recover.md#3-replace-a-lost-drive) instead.
4. Recreate every container.

   ```bash
   just deploy '' --limit pinas -e docker_recreate=always   # '': every role and stack; always: recreate unchanged containers too
   ```

5. After a good backup, delete the old copy, or it is backed up twice.

## Retire a drive

Remove its `drives` entry and deploy. The role never removes an fstab line: delete the drive's line from `/etc/fstab` by hand, then [detach it](#detach-a-drive). When it was the host's last btrfs drive, also empty `BTRFS_SCRUB_MOUNTPOINTS` and set `BTRFS_DEFRAG_PERIOD="none"` in `/etc/default/btrfsmaintenance`, then `sudo systemctl restart btrfsmaintenance-refresh`.

## Detach a drive

The example is `/mnt/backup`, whose units are `mnt-backup.*` (the mount path with `/` as `-`). `sdX` is the device from `lsblk`.

1. Stop what uses it: a running backup (`pgrep -a restic`) and each stack that mounts it (`docker compose down` in its folder under `/opt/stacks`; for the backup drive that includes `backups`).
2. Stop the automount, then the mount. A plain `umount` is undone by the next access.

   ```bash
   sudo systemctl stop mnt-backup.automount mnt-backup.mount
   ```

3. Check nothing holds it. Both print nothing when it is free.

   ```bash
   findmnt /mnt/backup
   sudo grep -l sdX1 /proc/*/mountinfo   # processes, containers included, that still see the drive
   ```

4. Flush and power it off, then unplug when the activity light stops.

   ```bash
   sync                                   # write out what is still in memory
   sudo udisksctl power-off -b /dev/sdX   # -b: the whole drive, not a partition
   ```

To mount it again: plug it in, `sudo systemctl start mnt-backup.automount`, and start the stacks (`docker compose up -d` in each).

## Copy a folder between drives

```bash
sudo rsync -aHAX --progress /mnt/old/photos/ /mnt/new/photos/
# sudo         so it can keep owners
# -a           keep owner, permissions, dates and symbolic links
# -H -A -X     also keep hard links, access lists and extended attributes
# trailing /   copy what is inside the folder (without it: /mnt/new/photos/photos)
# -n           dry run: copy nothing (add -v to list the files)
```

If it stops, run it again: it copies only what is missing or changed.

## Move an app's data

Each stack's folders are under `volumes:` in its `compose.yml` and can be anywhere the [local backup covers](./backups.md#choose-what-is-backed-up). For Immich's photos on one host:

```yaml
# config/stacks/immich/compose.pinas.yml
services:
  immich_server:
    volumes:
      - /mnt/primary/photos:/data   # replaces the mount at /data; "folder on the host:path in the container"
```

1. Write the new path, as above, or in the stack's own `compose.yml` for every host.
2. On the host, run `docker compose down` in `/opt/stacks/<stack>` and [copy the data](#copy-a-folder-between-drives).
3. Run `just deploy <stack> --limit pinas`, which recreates its containers. Check it works, then delete the old copy.

## Move an ext4 drive to btrfs

Format the drive fresh and copy the files back onto it. `btrfs-convert`, which changes the filesystem in place, is not used here: it packs neighbouring files into shared extents (pieces), and an extent's space is freed only once every file in it is rewritten, which takes free space a full drive does not have.

- With a second drive: [add it](#add-or-replace-a-drive), formatted btrfs, and move the data onto it.
- On the same drive:
  1. [Copy](#copy-a-folder-between-drives) everything to a drive with room (a locked [encrypted folder](./encryption.md) copies as its `.gocryptfs` folder and keeps its key).
  2. [Detach](#detach-a-drive) the drive.
  3. Format it with its old UUID ([`mkfs.btrfs -U`](./drive-health.md#a-drive-will-not-mount)), so the `drives` entry stays right.
  4. In its `drives` entry, set `fstype: btrfs`, then deploy:

     ```bash
     just deploy storage --limit pinas   # mounts it as btrfs
     ```

  5. Copy everything back.
- With no drive with room, the local backup is the copy: [replace a lost drive](./recover.md#3-replace-a-lost-drive).

A drive already converted with `btrfs-convert` gets that space back when every file is written out again. It needs free room of its largest file plus a few GB, and takes hours:

```bash
# -r: every file below; -czstd: compress (the files stay compressed), which forces a rewrite of shared pieces too; -f: write each file out before the next
sudo btrfs filesystem defragment -r -czstd -f <mount>
```

## Set an ext4 drive's reserved space

ext4 keeps 5% of a drive for root. With only that share left, a program running as another user, such as a database in a container, fails with `No space left on device` while `df` shows free space. [Preparing a drive](#prepare-a-drive) as shown keeps no share. For a drive formatted another way, set it once on the host; the drive remembers it, and it applies without a remount:

```bash
sudo tune2fs -m 1 /dev/disk/by-uuid/<uuid>   # -m 1: keep 1% for root instead of 5%
```

## Move Docker's storage

Docker keeps images, layers and volumes in `/var/lib/docker` and `/var/lib/containerd` on the root drive. A deploy can re-create all of it: state lives in bind mounts, and named volumes hold only caches. Two settings, Docker's and containerd's own, move them to a drive; Docker then does not start while that drive is missing.

1. Add the drive to `drives` and run `just deploy storage --limit pinas`.
2. Copy `docker_options` (`just settings docker_options` names its file) into the host's `vars.yml` and add the folder:

   ```yaml
   docker_options:   # becomes /etc/docker/daemon.json and replaces the default whole, so keep its other lines
     data-root: /mnt/data/docker-root
     log-driver: json-file
     log-opts: {max-size: "10m", max-file: "3"}
     default-address-pools:
       - {base: 172.16.0.0/12, size: 24}
   ```

3. Stop Docker and containerd on the host, so neither keeps running on the old location.

   ```bash
   sudo systemctl stop docker.service docker.socket containerd.service   # docker.socket too, or it restarts Docker
   ```

4. Write the new locations, start them, and deploy everything so the images are pulled and the containers recreated.

   ```bash
   sudo sed -i '1i root = "/mnt/data/docker-root/containerd"' /etc/containerd/config.toml   # on the host; 1i: insert as the first line. Edit a `root =` line already there instead
   just deploy base --limit pinas                           # from your laptop
   sudo systemctl start containerd.service docker.service   # on the host
   just deploy '' --limit pinas                             # from your laptop
   ```

5. When the stacks are healthy, delete the old contents of `/var/lib/docker` and `/var/lib/containerd`.

To go back, take `docker_options` out of `vars.yml` and the `root =` line out of `/etc/containerd/config.toml`, and repeat, then delete the folder on the data drive: the backup leaves it out only while the setting names it. Do not rsync layers: whiteouts, hard links and extended attributes copy badly.

## Mount plugged-in USB drives

With `usb_automount_enabled: true` and `just deploy storage,copyparty`, a USB drive or card reader you plug in is mounted at `/run/media/system/<label>`, where the logins of Copyparty's `"*"` entry, and those in `copyparty_drives_access`, see it under `/drives`. Nothing on it can run. It is read-only unless `usb_automount_writable_enabled: true`; a writable drive is repaired first (`fsck -y`) and appears when that ends.

Before unplugging one, stop its mount, then check and power it off as in [Detach a drive](#detach-a-drive), steps 3 and 4. A writable drive pulled while mounted can be corrupted.

```bash
systemctl list-units 'run-media-*'                     # the unit's name
sudo systemctl stop 'run-media-system-<label>.mount'
```

## Limits

- Drives in `drives` never appear under `/run/media`. A wrong `uuid` there mounts that drive a second time as a plugged-in one.
- Keep `usb_automount_enabled` off on a desktop OS: the desktop's own automounter mounts the drives too.
- With `usb_automount_writable_enabled`, put files inside a drive's folder in Copyparty's `/drives`. `/drives` itself is in RAM, so a file put there is lost at the next reboot.
- Docker's storage cannot be in an [encrypted folder](./encryption.md): its storage driver does not run on FUSE, and the deploy refuses it.
- The automount is armed at boot, so reboot once after the first deploy that adds a drive.
- On a Pi 4, or a Pi 5 without a 5 A supply, give a bus-powered hard drive a [powered hub](#a-drive-drops-out-or-its-writes-time-out-and-it-turns-read-only).
- Never run `docker volume prune -a`: it deletes the named volumes of stopped containers too.

## If it breaks

### Paths on a drive hang for 30 seconds, then fail with `No such device`

The drive is missing, and the containers that use it are down. Plug it in, then run `just deploy '' --limit pinas`: the next access mounts the drive, but stopped containers stay stopped.

### Every access to a drive returns an I/O error

A process still held the drive when it was pulled. Detach it, or reboot, then deploy:

```bash
sudo umount -l <mount>   # -l: detach now, clean up when the last user lets go
```

### A backup job's log says the backup drive `is not a mounted filesystem`

The backup drive dropped out. The apps keep running; the backups refuse to run rather than write to the root drive. Plug it in and the next run mounts it. To check now:

```bash
mountpoint /mnt/backup/.                # the trailing /. opens the path, which mounts the drive or fails
systemctl status mnt-backup.automount   # active (waiting) until something opens the path
```

### A drive drops out, or its writes time out and it turns read-only

A bus-powered hard drive cannot spin up: `dmesg` shows `ASC=0x4 ASCQ=0x1` (becoming ready), then `timing out command`. A Pi 4's USB ports share 1.2 A; a Pi 5's share 1.6 A only with a 5 A supply, else 600 mA. `vcgencmd get_throttled` does not see this. Use a powered hub, then replug the drive.

<details>
<summary>The fstab options the role adds</summary>

The role adds `x-systemd.automount,x-systemd.device-timeout=30s` to each drive's `options`, `nofail` unless yours has it (a drive that fails to mount cannot stop a headless host booting), and `errors=remount-ro` on ext4 unless yours sets `errors=`. It sets no `x-systemd.idle-timeout`: unmounting a quiet drive would leave a running container with a dead mount. systemd gives up after five failed mounts in 10 seconds; `sudo systemctl restart mnt-data.automount` arms it again.

</details>
