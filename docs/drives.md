# Drives

The `drives` list in `config/host_vars/<host>/vars.yml` names a host's data drives and what each one holds; the `storage` role mounts them. Switch: `storage_enabled` (on; off skips the role on a host that mounts its drives another way, and removes nothing). Settings: `just settings dir` lists every path. Finding a failing drive is in [drive-health.md](./drive-health.md).

## How it works

A `drives` entry is a mount point, the drive's UUID and the roles the drive fills. No stack names a drive: each data path defaults to a folder on the drive that has a role, so moving a role to another drive moves every default path with it.

```
/mnt/fast/                 role fast: small, busy data
├─ appdata/<service>/      fast_appdata_dir: databases and configs
├─ stacks/<stack>/         dockge_stacks_dir: your Dockge stacks
└─ restic-cache/
/mnt/primary/              role primary: bulk data
├─ appdata/<service>/      primary_appdata_dir: Immich's photos, Garage's blocks, Crafty's servers
└─ shared/                 copyparty_shared_dir: your files in Copyparty
/mnt/backup/               role backup
├─ restic-repo/            the local backup
├─ service-dumps/          database dumps
└─ logs/
/opt/services/<stack>/     root drive: the compose.yml and .env each deploy writes
/var/lib/docker/           root drive: Docker's images and layers
```

Each drive mounts on first access (a systemd automount). With the drive missing, that access fails after 30 seconds, so no container writes to the root drive in its place. Containers keep their data in bind mounts (a host folder shown inside the container) on these drives, where the backup reads it.

## Write the `drives` list

| Field | Meaning |
|---|---|
| `mount` | The mount point (required) |
| `uuid` | The ID written when the drive was formatted. `/dev/sdb1` changes with plug order; the UUID changes only on a reformat. Without it the entry is a folder on the root drive |
| `fstype` | `ext4` unless set. `btrfs` suits a drive with files you cannot replace ([which to pick](./drive-health.md#choose-btrfs-or-ext4)) |
| `reserved_percent` | ext4 only, needs a `uuid`: the share kept for root ([below](#set-an-ext4-drives-reserved-space)) |
| `options` | Mount options, `defaults` unless set |
| `roles` | Any of `fast`, `primary`, `backup`. None: the drive is only mounted |

One drive can hold several roles; with `fast` and `primary` on one drive the two `appdata` folders are one folder. A role is claimed by one drive per host. The deploy fails on a role claimed twice, an unknown role, or a stack that needs a role no drive has. The root drive (the one the OS boots from) is not listed.

### Examples

One drive for apps and backups. A backup on the drive that holds the data is lost with it, so add the cloud backup ([backups.md](./backups.md)). Without `primary`, Immich, Garage, Crafty and Copyparty cannot run.

```yaml
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data, roles: [fast, backup] }
```

An SSD for apps and files, and a backup drive:

```yaml
drives:
  - { uuid: "...", mount: /mnt/data,   roles: [fast, primary] }
  - { uuid: "...", mount: /mnt/backup, roles: [backup] }
```

A fast SSD, a bulk drive and a backup drive:

```yaml
drives:
  - { uuid: "...", mount: /mnt/data,   roles: [fast] }
  - { uuid: "...", mount: /mnt/bulk,   roles: [primary] }
  - { uuid: "...", mount: /mnt/backup, roles: [backup] }
```

A folder on the root drive for apps and files (no `uuid`, nothing goes in fstab). One root drive failure then loses the OS and the data together, and a database wears out an SD card. The `backup` role needs a `uuid`: the deploy refuses a backup on the root drive.

```yaml
drives:
  - { mount: /srv/data, roles: [fast, primary] }
  - { uuid: "...", mount: /mnt/backup, roles: [backup] }
```

## Prepare a drive

For a drive new to the host, before it goes in `drives`. Run on the host.

1. Identify it. Letters such as `sdc` change when you replug drives, so check the model and serial against the drive's label.

   ```bash
   lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE   # every drive, with model and serial
   sudo smartctl -i -d sat /dev/sdX         # -i: identity; -d sat: through a USB adapter
   ```

2. Look before wiping. A second-hand drive can hold files.

   ```bash
   sudo mount -o ro /dev/sdX1 /mnt/check    # -o ro: read-only; add -t ntfs-3g for NTFS
   sudo ls -la /mnt/check
   sudo umount /mnt/check
   ```

3. [Vet a used drive](./drive-health.md#vet-a-used-drive).
4. Partition and format. This wipes the drive.

   ```bash
   sudo wipefs -a /dev/sdX1                                    # erase the old filesystem's signature; skip if no partition
   sudo parted -s /dev/sdX mklabel gpt mkpart data 1MiB 100%   # one partition over the whole drive
   sudo apt install btrfs-progs                                # once, for mkfs.btrfs
   sudo mkfs.btrfs -L <label> /dev/sdX1                        # btrfs (set fstype: btrfs); or, for ext4:
   sudo mkfs.ext4 -L <label> -m 0 /dev/sdX1                    # -m 0: no share kept for root
   ```

5. Read the UUID for the `drives` entry.

   ```bash
   sudo blkid /dev/sdX1   # lsblk can lag behind a fresh format
   ```

With `usb_automount_enabled`, the host may mount the new filesystem at `/run/media/system/<label>` before its deploy. Once the deploy has added it to fstab, unmount that copy: `sudo umount /run/media/system/<label>`.

## Add or replace a drive

1. [Prepare the drive](#prepare-a-drive). Add its `drives` entry, or point an existing entry at the new `uuid`. If it takes the old drive's mount point, [detach the old drive](#detach-a-drive) first.
2. Mount it. Run no full deploy until the copy in step 3 is done: the stacks would start on the empty drive.

   ```bash
   just deploy storage --limit pinas   # only the storage role, only this host
   ```

3. Stop the containers that use the data (a database copied while running is corrupt), then [copy it](#copy-a-folder-between-drives). If the old drive died, [restore from a backup](./recover.md) instead.
4. Recreate every container: a container keeps its old mount until it is recreated, and a deploy skips one whose compose file did not change.

   ```bash
   just deploy '' --limit pinas -e docker_recreate=always   # '': every role and stack; always: recreate unchanged containers too
   ```

5. After a good backup, delete the old copy, or it is backed up twice.

Moving `fast` or `primary` to a drive of its own adds a path to the local backup, which starts a new [snapshot group](./backups.md#choose-what-is-backed-up).

## Retire a drive

Remove its `drives` entry and deploy. The role never removes an fstab line: delete the drive's line from `/etc/fstab` by hand, then [detach it](#detach-a-drive).

## Detach a drive

The example is `/mnt/backup`, whose units are `mnt-backup.*` (the mount path with `/` as `-`). `sdX` is the device from `lsblk`.

1. Stop what uses it: a running backup (`pgrep -a restic`) and each stack that mounts it (`docker compose down` in its folder under `/opt/services`; for the backup drive that includes `backups`). A container keeps its own copy of the mount, which `findmnt` on the host does not show.
2. Stop the automount, then the mount. A plain `umount` is undone by the next access.

   ```bash
   sudo systemctl stop mnt-backup.automount mnt-backup.mount
   ```

3. Check nothing holds it. Both print nothing when it is free; otherwise `sudo lsof /dev/sdX1` names the holder.

   ```bash
   findmnt /mnt/backup
   sudo grep -l sdX1 /proc/*/mountinfo   # processes, containers included, that still see the drive
   ```

4. Flush and power it off, then unplug when the activity light stops.

   ```bash
   sync                                # write out what is still in memory
   sudo udisksctl power-off -b /dev/sdX   # -b: the whole drive, not a partition
   ```

To mount it again: plug it in, `sudo systemctl start mnt-backup.automount`, open the path (`ls /mnt/backup/.`) and start the stacks (`docker compose up -d` in each).

## Copy a folder between drives

```bash
sudo rsync -aHAX --progress /mnt/old/photos/ /mnt/new/photos/
# sudo         so it can keep owners
# -a           keep owner, permissions, dates and symbolic links
# -H -A -X     also keep hard links, access lists and extended attributes
# --progress   show each file as it copies
# trailing /   copy what is inside the folder (without it: /mnt/new/photos/photos)
# -n           dry run: copy nothing (add -v to list the files)
```

If it stops, run it again: it copies only what is missing or changed.

## Move a service's data

Each stack's folders are settings (`just settings <stack>`, such as `immich_photos_dir`) and can point anywhere. With the local backup on, the deploy fails on a stack folder the backup does not cover ([backups.md](./backups.md#choose-what-is-backed-up)).

1. Set the new path in `config/host_vars/<host>/vars.yml`.
2. On the host, stop the stack and [copy its data](#copy-a-folder-between-drives).

   ```bash
   cd /opt/services/<stack> && docker compose down
   sudo rsync -aHAX <old path>/ <new path>/
   ```

3. Deploy the stack, check it works, then delete the old copy.

   ```bash
   just deploy <stack> --limit pinas
   ```

## Move an ext4 drive to btrfs

Reformatting erases the drive, so its files wait somewhere else. `rp` and the root restore form are defined in [recover.md](./recover.md#before-you-start).

1. Pick where the files wait. Another drive with room works for any drive. The local backup works only for a drive that holds just `primary`: a `fast` drive holds databases the backup has only as dumps, and files the backup leaves out are lost.
2. With an [encrypted folder](./encryption.md) on the drive, run `just lock pinas`, so a copy carries only the encrypted files. The backup holds the decrypted files: on that route, [set up each folder](./encryption.md#set-up-a-folder) again after step 7 and unlock it before step 8.
3. Backup route only: check the repository and take a fresh backup with the stacks running (the dumps need them).

   ```bash
   rp local.check --read-data-subset 100%   # read the whole repository; stop on any error
   sudo systemctl start backup-local        # a backup now
   rp local.snapshots --latest 1            # note this snapshot's ID
   ```

4. Stop the backup timers, then the stacks that use the drive (`docker compose down` in each).

   ```bash
   sudo systemctl stop backup-local.timer backup-cloud.timer backup-check.timer   # the next deploy starts them
   ```

5. Copy route only: `sudo rsync -aHAX <mount>/ <other drive>/<folder>/`.
6. Unmount and reformat with the same UUID. That keeps the `drives` entry and fstab right, and keeps the USB automount from taking the drive as a new one.

   ```bash
   sudo blkid /dev/sdX1                                        # note the UUID
   sudo systemctl stop mnt-<name>.automount mnt-<name>.mount   # unmount; <name> as in systemctl list-units 'mnt-*'
   sudo apt install btrfs-progs                                # once, for mkfs.btrfs
   sudo mkfs.btrfs -f -L <label> -U <old uuid> /dev/sdX1       # -f: overwrite the ext4 filesystem; -U: reuse the UUID
   ```

7. Set `fstype: btrfs` on the entry, drop `reserved_percent`, and run `just deploy storage --limit pinas`.
8. Put the files back: copy them back with rsync, or restore the snapshot from step 3.

   ```bash
   sudo resticprofile -c /opt/services/scripts/profiles.yaml local.restore <ID> --no-cache --include <mount> --target /
   ```

9. From your laptop: `just deploy '' --limit pinas`.

The next backup reads every file again, so it takes longer once. `btrfs-convert` (in place) is not used: its own docs suggest a new filesystem and a copy.

## Set an ext4 drive's reserved space

ext4 keeps 5% of a drive for root. Once only that share is left, a program running as another user, such as a database in a container, fails with `No space left on device` while `df` still shows free space. A data drive holds no system files, so 1% is enough: set `reserved_percent: 1` on its entry and run `just deploy storage`. It applies at once, with no remount. A drive without the field is left alone.

```bash
sudo tune2fs -l /dev/disk/by-uuid/<uuid> | grep -i "block count"   # reserved blocks divided by block count is the share
```

## Move Docker's storage

Docker keeps images, layers and volumes in `/var/lib/docker` and `/var/lib/containerd` on the root drive. State lives in bind mounts under a drive role, never there, so a deploy can re-create all of it; named volumes hold only rebuildable caches. To put it on a drive, set `docker_data_root`, which moves both folders. Docker then does not start while that drive is missing.

1. Add the drive to `drives` and run `just deploy storage --limit pinas`.
2. Set `docker_data_root: "/mnt/data/docker-root"` in the host's `vars.yml`.
3. Stop Docker and containerd on the host. A deploy restarts them only when it writes their config, so a failed run could leave the old settings running.

   ```bash
   sudo systemctl stop docker.service docker.socket containerd.service   # docker.socket too, or it restarts Docker
   ```

4. Write the new location:

   ```bash
   just deploy base --limit pinas
   ```

5. Start them, then deploy everything so the images are pulled and the containers recreated.

   ```bash
   sudo systemctl start containerd.service docker.service
   just deploy '' --limit pinas
   ```

6. When the stacks are healthy, delete the old contents of `/var/lib/docker` and `/var/lib/containerd`.

To go back, set `docker_data_root: ""` and repeat. Do not rsync layers: whiteouts, hard links and extended attributes copy badly.

`docker volume ls` can list volumes left by old project names. Remove one after checking no container uses it. Never run `docker volume prune -a`: it also removes the named volumes of stopped containers.

```bash
docker ps -a --filter volume=<name>   # prints nothing when no container uses it
docker volume rm <name>
```

## Mount plugged-in USB drives

Set `usb_automount_enabled: true` and any USB drive or card reader you plug in is mounted at `/run/media/system/<label>`. Copyparty's admins see them under `/drives`.

```bash
just deploy storage,copyparty --limit pinas
```

- They are read-only unless `usb_automount_writable: true`, which lets Copyparty's admins change and delete files. A writable drive is checked and repaired first (`fsck -y`) and appears when the check ends.
- Nothing on them can run (`nosuid,nodev,noexec`).
- Unmount before unplugging, or a writable drive can be corrupted. `systemctl list-units 'run-media-*'` shows the unit name; stop it, then power off as in [Detach a drive](#detach-a-drive), step 4.

  ```bash
  sudo systemctl stop 'run-media-system-<label>.mount'
  ```

## Limits

- Drives in `drives` never appear under `/run/media`. A wrong `uuid` there mounts that drive a second time as a plugged-in one.
- Keep `usb_automount_enabled` off on a desktop OS: the desktop's own automounter mounts the drives too.
- Docker's storage cannot be in an [encrypted folder](./encryption.md): its storage driver does not run on FUSE, and the deploy refuses it.
- The automount is armed at boot, so reboot once after the first deploy that adds a drive.

## If it breaks

### Paths on a drive hang for 30 seconds, then fail with `No such device`

The drive is missing, and the containers that use it are down. Nothing is written under the mount point. Plug it in, then start the stacks: the next access mounts the drive, but stopped containers stay stopped.

```bash
just deploy '' --limit pinas
```

### Every access to a drive returns an I/O error

A process still held the drive when it was pulled. Run `sudo umount -l <mount>` (`-l`: detach now, clean up when the last user lets go) or reboot, then deploy.

### A backup job's log says the backup drive `is not a mounted filesystem`

The backup drive dropped out. The apps keep running; the backups refuse to run rather than write to the root drive. Plug it in and the next run mounts it. To check now:

```bash
mountpoint /mnt/backup/.                # the trailing /. mounts it, or fails if it is missing
systemctl status mnt-backup.automount   # active (waiting) until something opens the path
```

A drive that keeps dropping out is usually short of power; several dropping together on a bus-powered host almost always are, and a powered hub fixes it. On a Raspberry Pi:

```bash
vcgencmd get_throttled                        # 0x0 means no under-voltage
dmesg | grep -iE 'sdb|voltage|over-current'   # over-current: the USB ports' own limit
```

### A drive will not mount

The filesystem is damaged: [drive-health.md](./drive-health.md#a-drive-will-not-mount).

<details>
<summary>The fstab options the role adds</summary>

The role adds `x-systemd.automount,x-systemd.device-timeout=30s` to each drive's `options`, `nofail` unless yours has it, and `errors=remount-ro` on ext4 unless yours sets `errors=`. systemd turns each fstab line into two units, such as `mnt-data.automount` and `mnt-data.mount`.

- `nofail`: a drive that fails to mount cannot stop a headless host booting.
- No `x-systemd.idle-timeout`: it would unmount a quiet drive, and a running container would keep its dead mount.
- `mnt-data.automount` is `active (waiting)` and `mnt-data.mount` inactive until something opens the path; `df` shows the drive only after that.
- `sudo systemctl restart mnt-data.automount` mounts again by hand. systemd gives up after five failed mounts in 10 seconds, which a broken filesystem causes, and leaves a plain folder.
- `mountpoint -q <mount>/.`: the trailing `/.` opens the path, which mounts the drive or fails. Without it `mountpoint` succeeds on the placeholder of a missing drive. The deploy and the backups check drives this way.

</details>
