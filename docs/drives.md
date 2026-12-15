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

Format the drive fresh and copy the files back onto it. `btrfs-convert`, which changes the filesystem in place, is not used here: it packs neighbouring files into shared extents, and an extent's space is freed only once every file in it is rewritten, which takes free space a full drive does not have.

- With a second drive: [add it](#add-or-replace-a-drive), formatted btrfs, and move the data onto it.
- On the same drive: [copy](#copy-a-folder-between-drives) everything to a drive with room (a locked [encrypted folder](./encryption.md) copies as its `.gocryptfs` folder and keeps its key), [detach](#detach-a-drive) it, format it with its old UUID ([`mkfs.btrfs -U`](./drive-health.md#a-drive-will-not-mount)) so the `drives` entry stays right, set `fstype: btrfs`, drop `reserved_percent`, run `just deploy storage`, and copy back.
- With no drive with room, the local backup is the copy: [replace a lost drive](./recover.md#3-replace-a-lost-drive).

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
- With `usb_automount_writable_enabled`, put files inside a drive's folder in Copyparty's `/drives`. `/drives` itself is in RAM, so a file put there is lost at the next reboot.
- Docker's storage cannot be in an [encrypted folder](./encryption.md): its storage driver does not run on FUSE, and the deploy refuses it.
- The automount is armed at boot, so reboot once after the first deploy that adds a drive.
- A Raspberry Pi cannot reliably spin up a bus-powered hard drive next to other USB devices: [give it a powered hub](#a-drive-drops-out-or-its-writes-time-out-and-it-turns-read-only).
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

### A drive drops out, or its writes time out and it turns read-only

The drive is short of power. A Raspberry Pi's USB ports share one current budget (1.2 A on a Pi 4; 1.6 A on a Pi 5 with a 5 A supply), and a bus-powered hard drive needs about 1 A while it spins up. When it cannot spin up, it answers `Logical unit is in process of becoming ready` (`ASC=0x4 ASCQ=0x1` in `dmesg`), its writes time out (`timing out command, waited 180s`), and the filesystem turns itself read-only. A drive that tests fine on another computer still fails this way. `vcgencmd get_throttled` stays `0x0`: it reports the Pi's own supply, not the ports' limit. Add up what the plugged-in devices ask for:

```bash
grep . /sys/bus/usb/devices/*/bMaxPower   # each device's declared draw; over the budget means a powered hub
```

The fix is a powered USB hub, or a drive with its own supply. Then unplug and replug the drive: a writable plug-in is checked before it mounts again.

<details>
<summary>The fstab options the role adds</summary>

The role adds `x-systemd.automount,x-systemd.device-timeout=30s` to each drive's `options`, `nofail` unless yours has it (a drive that fails to mount cannot stop a headless host booting), and `errors=remount-ro` on ext4 unless yours sets `errors=`. It sets no `x-systemd.idle-timeout`: unmounting a quiet drive would leave a running container with a dead mount. systemd gives up after five failed mounts in 10 seconds; `sudo systemctl restart mnt-data.automount` arms it again.

</details>
