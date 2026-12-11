# Drives

The `drives` list in `config/host_vars/<host>/vars.yml` names a host's data drives and what each holds; the `storage` role mounts them. Switch: `storage_enabled`, off for a host that mounts its drives another way; the backup then checks only the entries with a `uuid` are mounted. Settings: `just settings dir` lists every path. Needs: nothing. Finding a failing drive is in [drive-health.md](./drive-health.md).

## How it works

A `drives` entry is a mount point, the drive's UUID and the roles the drive fills. No stack names a drive: each data path defaults to a folder on the drive that has a role, so moving a role to another drive moves every default path with it.

```
/mnt/fast/                 role fast: small, busy data
├─ appdata/<app>/          fast_appdata_dir: databases and configs
├─ stacks/<stack>/         dockge_stacks_dir: your Dockge stacks
└─ restic-cache/
/mnt/primary/              role primary: bulk data
├─ appdata/<app>/          primary_appdata_dir: Immich's photos, Garage's blocks, Crafty's servers
└─ shared/                 copyparty_shared_dir: your files in Copyparty
/mnt/backup/               role backup
├─ restic-repo/            the local backup
├─ stack-dumps/            database dumps
└─ logs/
/opt/stacks/<stack>/       root drive: the compose.yml and .env each deploy writes
/var/lib/docker/           root drive: Docker's images and layers
```

Each drive mounts on first access (a systemd automount). With the drive missing, that access fails after 30 seconds and nothing is written under the mount point. A filesystem too damaged to mount is the exception: systemd gives up and leaves a plain folder, and a container that starts then writes to the root drive ([the fix](./drive-health.md#a-drive-will-not-mount)).

Containers keep their data in bind mounts on these drives, where the backup reads it. A container keeps the mount it was created with ([deploy.md](./deploy.md#recreate-containers)), so every move of data is the same four steps: stop the containers (a database copied while running is corrupt), copy, point the `drives` entry or the path setting at the new place, recreate the containers. The tasks below give what differs.

## Write the `drives` list

| Field | Meaning |
|---|---|
| `mount` | The mount point (required) |
| `uuid` | The ID written when the drive was formatted. `/dev/sdb1` changes with plug order; the UUID changes only on a reformat. Without it the entry is a folder on the root drive |
| `fstype` | `ext4` unless set (no checksums), or `btrfs` ([which to pick](./drive-health.md#choose-btrfs-or-ext4)) |
| `reserved_percent` | ext4 only: the share kept for root ([below](#set-an-ext4-drives-reserved-space)) |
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
  - { uuid: "...", mount: /mnt/backup, roles: [backup] }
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

With `usb_automount_enabled`, the host may mount the new filesystem at `/run/media/system/<label>` first. After the deploy that adds it to fstab, run `sudo umount /run/media/system/<label>`.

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

Moving `fast` or `primary` to a drive of its own adds a path to the local backup, which starts a new [snapshot group](./backups.md#choose-what-is-backed-up).

## Retire a drive

Remove its `drives` entry and deploy. The role never removes an fstab line: delete the drive's line from `/etc/fstab` by hand, then [detach it](#detach-a-drive).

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

Each stack's folders are settings (`just settings <stack>`, such as `immich_photos_dir`) and can point anywhere the [local backup covers](./backups.md#choose-what-is-backed-up).

1. Set the new path in `config/host_vars/<host>/vars.yml`.
2. On the host, run `docker compose down` in `/opt/stacks/<stack>` and [copy the data](#copy-a-folder-between-drives).
3. Run `just deploy <stack> --limit pinas`, which recreates its containers. Check it works, then delete the old copy.

## Move an ext4 drive to btrfs

[`btrfs-convert`](https://btrfs.readthedocs.io/en/latest/btrfs-convert.html) turns the drive into btrfs where it is: it writes btrfs's metadata into the free space, leaves the files where they are, adds a checksum for every block, and keeps the ext4 filesystem as an image, so `btrfs-convert -r` undoes it until the image is deleted. It needs no second drive. Upstream says to consider a new filesystem and a copy first, where a second drive has room ([copy the mount](#copy-a-folder-between-drives), `mkfs.btrfs -f -U <old uuid>`, copy back); on either route the local backup is the fallback.

1. Check the backup and take a fresh one ([`rp`](./recover.md#before-you-start)):

   ```bash
   rp local.check                      # reads all of it, as the monthly check does; stop on any error
   sudo systemctl start backup-local   # a backup now
   ```

2. Stop the backup timers ([recover.md](./recover.md#3-replace-a-lost-drive), step 1), lock any [encrypted folder](./encryption.md) on the drive (`just lock pinas`) and stop every container that uses it. Then unmount:

   ```bash
   sudo fuser -vm /mnt/<name>                                  # what still uses the drive; must list nothing
   sudo systemctl stop mnt-<name>.automount mnt-<name>.mount   # unmount; <name> as in systemctl list-units 'mnt-*'
   ```

3. Check, then convert. Converting takes about as long as reading the drive; a transient unit keeps it going if SSH drops:

   ```bash
   sudo e2fsck -f -p /dev/sdX1                                 # -f: check even if clean; -p: safe fixes only
   # --wait: stay until it ends; --collect: forget the unit after; --uuid copy, --copy-label: keep the UUID and label
   sudo systemd-run --unit=btrfs-convert --wait --collect btrfs-convert --uuid copy --copy-label /dev/sdX1
   journalctl -u btrfs-convert                                 # its output
   ```

   The UUID stays, so the `drives` entry stays right.

4. Set `fstype: btrfs` on the entry, drop `reserved_percent`, and run `just deploy storage --limit pinas`, which mounts it. [Run a scrub](./drive-health.md#run-a-scrub-now), which reads every block once; it must report no errors. Until step 5 the conversion can be undone, with the drive unmounted, then `fstype: ext4` again:

   ```bash
   sudo btrfs-convert -r /dev/sdX1   # -r: roll back to the saved ext4 filesystem
   ```

5. A converted drive has all its space in data chunks, so metadata has no room to grow; a write fails with `No space left on device` while `df` shows free space. A balance frees whole chunks, but it needs room to start, so lend the drive a 4 GB file from the root drive until metadata is done:

   ```bash
   sudo btrfs subvolume delete /mnt/<name>/ext2_saved        # the ext4 image; this ends the undo
   sudo fallocate -l 4G /var/tmp/spare.img                   # the loan
   loop=$(sudo losetup -f --show /var/tmp/spare.img)         # the file as a block device
   sudo btrfs device add "$loop" /mnt/<name>                 # btrfs can put new chunks on it
   sudo btrfs balance start -ddevid=1,usage=50 /mnt/<name>   # repacks the drive's data chunks under half full, freeing the rest
   sudo btrfs balance start -mconvert=dup /mnt/<name>        # two copies of metadata, as a new btrfs keeps, so a scrub repairs it
   sudo btrfs balance start -musage=0 /mnt/<name>            # drops the empty metadata chunks the conversion leaves
   sudo btrfs balance start -musage=20 /mnt/<name>           # packs the rest
   sudo btrfs device remove "$loop" /mnt/<name>              # moves anything on the loan back
   sudo losetup -d "$loop" && sudo rm /var/tmp/spare.img
   sudo btrfs filesystem usage /mnt/<name>                   # Metadata and System say DUP; "Device unallocated" is a few GiB
   ```

   - A balance that stops with `No space left on device`: run it again with a lower `usage` (10, then 30, then 50). A `single` line left under Metadata or System: run `sudo btrfs balance start -mconvert=dup,soft /mnt/<name>` again.
   - Until `device remove` finishes the drive needs the file: after a reboot in between, run the `losetup` line again before mounting.

6. Unlock and deploy everything (`just deploy '' --limit pinas`), which starts the stacks and timers and installs the monthly scrub.

## Set an ext4 drive's reserved space

ext4 keeps 5% of a drive for root. With only that share left, a program running as another user, such as a database in a container, fails with `No space left on device` while `df` shows free space. On a data drive set `reserved_percent: 1` on its entry and run `just deploy storage`; it applies without a remount.

## Move Docker's storage

Docker keeps images, layers and volumes in `/var/lib/docker` and `/var/lib/containerd` on the root drive. A deploy can re-create all of it: state lives in bind mounts, and named volumes hold only caches. `docker_data_root` moves both folders to a drive; Docker then does not start while that drive is missing.

1. Add the drive to `drives` and run `just deploy storage --limit pinas`.
2. Set `docker_data_root: "/mnt/data/docker-root"` in the host's `vars.yml`.
3. Stop Docker and containerd on the host, so neither keeps running on the old location.

   ```bash
   sudo systemctl stop docker.service docker.socket containerd.service   # docker.socket too, or it restarts Docker
   ```

4. Write the new location, start them, and deploy everything so the images are pulled and the containers recreated.

   ```bash
   just deploy base --limit pinas                           # from your laptop
   sudo systemctl start containerd.service docker.service   # on the host
   just deploy '' --limit pinas                             # from your laptop
   ```

5. When the stacks are healthy, delete the old contents of `/var/lib/docker` and `/var/lib/containerd`.

To go back, set `docker_data_root: ""` and repeat, then delete the folder on the data drive: the backup leaves it out only while the setting names it. Do not rsync layers: whiteouts, hard links and extended attributes copy badly.

## Mount plugged-in USB drives

With `usb_automount_enabled: true` and `just deploy storage,copyparty`, a USB drive or card reader you plug in is mounted at `/run/media/system/<label>`, where Copyparty's admins see it under `/drives`. Nothing on it can run. It is read-only unless `usb_automount_writable_enabled: true`; a writable drive is repaired first (`fsck -y`) and appears when that ends.

Unmount before unplugging, or a writable drive can be corrupted, then power off as in [Detach a drive](#detach-a-drive), step 4.

```bash
systemctl list-units 'run-media-*'                     # the unit's name
sudo systemctl stop 'run-media-system-<label>.mount'
```

## Limits

- Drives in `drives` never appear under `/run/media`. A wrong `uuid` there mounts that drive a second time as a plugged-in one.
- Keep `usb_automount_enabled` off on a desktop OS: the desktop's own automounter mounts the drives too.
- Docker's storage cannot be in an [encrypted folder](./encryption.md): its storage driver does not run on FUSE, and the deploy refuses it.
- The automount is armed at boot, so reboot once after the first deploy that adds a drive.
- Never run `docker volume prune -a`: it deletes the named volumes of stopped containers too.

## If it breaks

### Paths on a drive hang for 30 seconds, then fail with `No such device`

The drive is missing, and the containers that use it are down. Plug it in, then run `just deploy '' --limit pinas`: the next access mounts the drive, but stopped containers stay stopped.

### Every access to a drive returns an I/O error

A process still held the drive when it was pulled. Run `sudo umount -l <mount>` (`-l`: detach now, clean up when the last user lets go) or reboot, then deploy.

### A backup job's log says the backup drive `is not a mounted filesystem`

The backup drive dropped out. The apps keep running; the backups refuse to run rather than write to the root drive. Plug it in and the next run mounts it. To check now:

```bash
mountpoint /mnt/backup/.                # the trailing /. opens the path, which mounts the drive or fails
systemctl status mnt-backup.automount   # active (waiting) until something opens the path
```

### A drive keeps dropping out

It is usually short of power; several dropping together on a bus-powered host almost always are, and a powered hub fixes it. On a Raspberry Pi:

```bash
vcgencmd get_throttled                        # 0x0 means no under-voltage
dmesg | grep -iE 'sdb|voltage|over-current'   # over-current: the USB ports' own limit
```

<details>
<summary>The fstab options the role adds</summary>

The role adds `x-systemd.automount,x-systemd.device-timeout=30s` to each drive's `options`, `nofail` unless yours has it (a drive that fails to mount cannot stop a headless host booting), and `errors=remount-ro` on ext4 unless yours sets `errors=`. It sets no `x-systemd.idle-timeout`: unmounting a quiet drive would leave a running container with a dead mount. systemd gives up after five failed mounts in 10 seconds; `sudo systemctl restart mnt-data.automount` arms it again.

</details>
