# Drives

You list a host's drives in `config/host_vars/<host>/vars.yml` (`drives`, default `[]`). The deploy's `storage` step mounts them and makes the ansible user the owner of each drive's top folder. `storage_enabled: false` skips it on a host that mounts its drives another way.

| Field | Meaning |
|---|---|
| `mount` | The drive's mount point (required) |
| `uuid` | The drive's UUID ([read it](#preparing-a-drive)). No `uuid`: a folder on the root drive ([below](#using-the-root-drive-for-fast-or-primary)) |
| `fstype` | Filesystem, default `ext4`. `btrfs` is recommended for a drive with files you cannot replace ([why](#btrfs)) |
| `reserved_percent` | Optional, ext2/3/4 only: the share kept for root ([why](#reserved-space)). Needs a `uuid` |
| `options` | Mount options, default `defaults` |
| `roles` | The roles the drive fills. None means only mounted |

| Role | Holds |
|---|---|
| `fast` | Each service's state (`appdata/<service>`: databases, configs), your Dockge stacks and the restic cache |
| `primary` | Bulk data (`appdata/<service>`: Immich's photos, Garage's blocks, Crafty's servers) and Copyparty's `shared/` |
| `backup` | The local restic repository, the database dumps and the backup logs |

One drive can hold several roles. Each role is claimed by at most one drive per host; a duplicate claim or an unknown role fails the deploy. A stack that needs a role no drive claims fails the deploy with a message naming the role.

A UUID is an ID written when a drive is formatted. Names like `/dev/sdb1` change with plug order; the UUID does not, so `drives` and `/etc/fstab` use it. Reformatting gives a new UUID.

## What lives where

Mount points below are examples; yours are the `mount` values. `just settings dir` lists every path setting and its default.

```
/mnt/fast/                 fast drive
├─ appdata/<service>/      fast_appdata_dir: each service's state
├─ stacks/<stack>/         dockge_stacks_dir: your Dockge stacks
└─ restic-cache/           restic's cache
/mnt/primary/              primary drive
├─ appdata/<service>/      primary_appdata_dir: each service's bulk data
└─ shared/                 copyparty_shared_dir: your files in Copyparty
/mnt/backup/               backup drive
├─ restic-repo/            the local repository
├─ service-dumps/          database dumps, made before each backup
└─ logs/
/opt/services/<stack>/     root drive: compose.yml and .env the deploy writes (overwritten each deploy)
/var/lib/docker/           root drive: Docker's images and layers (movable: Docker's own storage)
```

A service with more than one folder uses one subfolder each (`appdata/immich/postgres`, `appdata/immich/photos`). If one drive has both `fast` and `primary`, the two `appdata` folders are the same folder.

Containers keep their data in *bind mounts* (a host folder shown inside the container), so it sits on a drive you chose, where the backup sees it. Docker *volumes*, private stores in Docker's own folder, hold only rebuildable caches.

## Examples

A host needs a drive for each role its stacks use, and `backup` where `backup_local_enabled` is true ([backups.md](./backups.md)). The root drive (the one the OS boots from) is not listed.

One drive for apps and backups. A backup on the drive that holds the data is lost with it; `backup_cloud_enabled: true` adds an offsite copy. Without `primary`, Immich, Garage, Crafty and Copyparty cannot run.

```yaml
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data, roles: [fast, backup] }
```

An SSD for apps and files, plus a backup drive:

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

### How a drive is mounted

Each drive mounts through a systemd automount: the first access to the path mounts it. With the drive missing, that access fails after 30 seconds instead of letting a container write to the root drive. The reboot after the first deploy arms this. When a drive is gone or broken: [a drive is missing](./troubleshooting.md#a-drive-is-missing), [a drive will not mount](./troubleshooting.md#a-drive-will-not-mount).

<details>
<summary>The fstab options and what each does</summary>

The role adds `x-systemd.automount,x-systemd.device-timeout=30s` to each drive's `options`, and `nofail` unless yours has it. systemd turns each fstab line into two units, such as `mnt-data.automount` and `mnt-data.mount` (the mount path with `/` as `-`).

- **Automount:** at boot systemd puts a placeholder on the mount point and mounts the real drive on first access. A missing drive makes that access fail with `No such device` after 30 seconds; once it is back, the next access mounts it.
- **`nofail`:** a drive that fails to mount cannot stop a headless host booting.
- **No idle timeout:** `x-systemd.idle-timeout` would unmount a quiet drive, and a running container would keep its dead mount.
- **Status:** `mnt-data.automount` is `active (waiting)` and `mnt-data.mount` inactive until something opens the path; `df` shows the drive only after that.
- **Remount by hand:** `sudo systemctl restart mnt-data.automount`. systemd gives up after five failed mounts in 10 seconds (a broken filesystem does that), leaving a plain folder.
- **`mountpoint -q <mount>/.`:** the trailing `/.` opens the path, which mounts the drive or fails. Without it `mountpoint` succeeds on the placeholder of a missing drive. The deploy and the backups check drives this way.

</details>

## Preparing a drive

For a drive new to the host, before it goes in `drives`. Run on the host.

1. **Identify it.** Letters such as `sdc` change when you replug drives: check the model and serial against the drive's label before you wipe it.

   ```bash
   lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE   # every drive, with model and serial
   sudo smartctl -i -d sat /dev/sdX         # -d sat: works through a USB adapter
   ```

2. **Look before wiping.** A second-hand drive can hold files:

   ```bash
   sudo mount -o ro /dev/sdX1 /mnt/check    # -o ro: read-only; add -t ntfs-3g for NTFS
   sudo ls -la /mnt/check
   sudo umount /mnt/check
   ```

3. **Vet a used drive** with SMART and a read-only scan ([Drive damage and wear](#drive-damage-and-wear)).
4. **Partition and format.** This wipes the drive. A drive bought as exFAT or NTFS needs it.

   ```bash
   sudo wipefs -a /dev/sdX1                                       # erase the old filesystem's signature; skip if no partition
   sudo parted -s /dev/sdX mklabel gpt mkpart data 1MiB 100%      # one partition over the whole drive
   sudo mkfs.btrfs -L <label> /dev/sdX1                           # btrfs (fstype: btrfs); or, for ext4:
   sudo mkfs.ext4 -L <label> -m 0 /dev/sdX1                       # -m 0: no root reserve (see Reserved space)
   ```

   Which one: [btrfs](#btrfs).

5. **Read the UUID** with `sudo blkid /dev/sdX1` (`lsblk` can lag) and put it in the `drives` entry.

## Adding, replacing or retiring a drive

1. [Prepare the drive](#preparing-a-drive). Add a `drives` entry for it, or point an existing one at its new `uuid`, with `roles` updated. If it takes the old drive's mount point, [detach the old drive](#detach-a-drive) first.
2. Mount it:

   ```bash
   just deploy storage --limit <host>
   ```

3. Copy the data over, with the containers using it stopped (a database copied while running is corrupt). If the old drive died, restore from a backup instead ([backups.md](./backups.md)).

   ```bash
   # -a: keep owners, modes and times; -H: hard links; -A: ACLs; -X: extended attributes.
   # The trailing / on the source copies its contents, not the folder itself.
   sudo rsync -aHAX <old path>/ <new path>/
   ```

4. Recreate every container, since a container keeps its old mount until it is recreated, and a deploy skips one whose compose file did not change:

   ```bash
   just deploy '' --limit <host> -e docker_recreate=always   # '': every role and stack; always: recreate unchanged containers
   ```

To retire a drive, remove its entry. The role never removes an fstab line: delete it from `/etc/fstab` by hand and `sudo umount` the drive.

## Detach a drive

The examples use `/mnt/backup`, whose units are `mnt-backup.*`. Replace `sdX` with the device from `lsblk`.

1. Stop whatever uses it: a running backup (`pgrep -a restic`) and the stacks that mount it (`docker compose down` in each folder under `/opt/services` that does, including `backups` for the backup drive). A container keeps its own copy of the mount, which `findmnt` on the host does not show.
2. Stop the automount, then the mount (the next access would undo a plain unmount):

   ```bash
   sudo systemctl stop mnt-backup.automount mnt-backup.mount
   ```

3. Check nothing holds it. Both commands print nothing when it is free; if one does print, `sudo lsof /dev/sdX1` names the holder.

   ```bash
   findmnt /mnt/backup
   sudo grep -l sdX1 /proc/*/mountinfo   # processes, containers included, that still see the drive
   ```

4. Flush and power it off, then unplug when the activity light stops:

   ```bash
   sync
   sudo udisksctl power-off -b /dev/sdX
   ```

To mount it again: plug it in, `sudo systemctl start mnt-backup.automount`, open the path (`ls /mnt/backup/.`), and start the stacks again (`docker compose up -d` in each). To move it to another host, remove its `drives` entry and its fstab line first.

## Move one service's data

Each stack's folders are settings (`just settings <stack>` lists them, such as `immich_photos_dir`). You can set any path in `config/host_vars/<host>/vars.yml`. The local backup must cover the new path: by default it covers only the `fast` and `primary` drives, and with `backup_local_enabled` a deploy fails on a stack folder outside every backed-up path ([backups.md](./backups.md)).

1. Set the new path in `config/host_vars/<host>/vars.yml`.
2. Stop the stack and copy its data (flags as in [Adding, replacing or retiring a drive](#adding-replacing-or-retiring-a-drive)):

   ```bash
   cd /opt/services/<stack> && docker compose down
   sudo rsync -aHAX <old path>/ <new path>/
   ```

3. Deploy the stack, check it works, then delete the old copy by hand:

   ```bash
   just deploy <stack> --limit <host>
   ```

## Reserved space

An ext4 drive keeps a share of its blocks for root (5% by default). Once only that share is left, programs running as other users, such as a database in a container, fail with "No space left on device" while `df` still shows free space. On a data drive, set `reserved_percent: 1` on its entry and deploy; it applies at once, with no remount, and `5` puts it back. A drive without the field is not touched.

<details>
<summary>What the number means and how to read it</summary>

- **The number** is a percentage of the whole drive: 5 keeps about 23 GiB on a 466 GiB filesystem, 1 about 4.7 GiB. A data drive holds no system files, so 1 is enough.
- **Read it:** `sudo tune2fs -l /dev/disk/by-uuid/<uuid> | grep -i "block count"` (reserved blocks divided by block count).
- Lowering the reserve gives back only the margin; free space as well. The local backup refuses to run on a backup drive 95% full or more.

</details>

## Using the root drive for fast or primary

A `drives` entry with no `uuid` is a folder on the root drive. Nothing goes in fstab:

```yaml
drives:
  - { mount: /srv/data, roles: [fast, primary] }
  - { uuid: "...", mount: /mnt/backup, roles: [backup] }
```

The `backup` role needs an entry with a `uuid` (the deploy fails otherwise): a backup on the root drive dies with it. One root drive failure then loses the OS and the data together, and a database wears out an SD card.

## Plugged-in USB drives

Set `usb_automount_enabled: true` for the host (off by default), and any USB drive or card reader you plug in is mounted at `/run/media/system/<label>`. Copyparty's admins see them under `/drives`. Apply it with:

```bash
just deploy storage,copyparty --limit <host>
```

- **Read-only** unless `usb_automount_writable: true`, which lets Copyparty's admins change and delete files there. Nothing on a plugged-in drive can run (`nosuid,nodev,noexec`). A writable drive is checked first (`fsck -y`, which repairs) and appears when the check ends.
- **Unmount before unplugging**, or a writable drive can be corrupted. `systemctl list-units 'run-media-*'` shows the unit name; stop it, then power off as in [Detach a drive](#detach-a-drive) step 4:

  ```bash
  sudo systemctl stop 'run-media-system-<label>.mount'
  ```

- Drives in `drives` never appear here. A wrong `uuid` there means that drive is also mounted a second time here.
- Keep it off on a desktop OS: the desktop's own automounter mounts them too.

## Docker's own storage

Docker keeps images, layers and volumes under `/var/lib/docker` and `/var/lib/containerd` on the root drive unless you move them. **The rule: state lives in bind mounts under a drive role, never in Docker's own storage**, so anything there can be removed and re-created by a deploy. A stack of your own follows the same rule.

Docker's storage cannot be inside an encrypted folder: its storage driver (overlay2) does not run on FUSE, which gocryptfs uses, and the deploy fails if you try.

<details>
<summary>Put Docker's storage on a drive, go back, leftover volumes</summary>

Docker keeps layers through containerd, and Docker's `data-root` does not move those, so the deploy sets both from one setting, `docker_data_root`.

1. Add the drive to `drives` and run `just deploy storage --limit <host>`.
2. Set `docker_data_root: "/mnt/data/docker-root"` in `config/host_vars/<host>/vars.yml`.
3. Stop Docker and containerd by hand (`docker.socket` too, or socket activation restarts Docker mid-change). A deploy restarts them only when it writes their config, so a failed run could leave the old settings running.

   ```bash
   sudo systemctl stop docker.service docker.socket containerd.service
   ```

4. Write the new location (`data-root` in `/etc/docker/daemon.json`, `root` in `/etc/containerd/config.toml`):

   ```bash
   just deploy base --limit <host>
   ```

5. Start them, then deploy everything so Compose pulls the images and recreates the containers:

   ```bash
   sudo systemctl start containerd.service docker.service
   just deploy '' --limit <host>
   ```

6. When the stacks are healthy, delete the old contents of `/var/lib/docker` and `/var/lib/containerd`.

To go back, set `docker_data_root: ""` and repeat. Do not `rsync` layers: whiteouts, hard links and extended attributes copy badly. The old directory stays as unused space until you `sudo rm -r` it.

**Leftover volumes:** `docker volume ls` can list volumes from old project names. Check no container mounts one, then remove it. Never `docker volume prune -a`: it also removes named volumes of stopped containers, such as Immich's model cache.

```bash
docker ps -a --filter volume=<name>   # prints nothing when no container uses it
docker volume rm <name>
```

</details>

## Corruption

What protects the data from a drive that goes bad, and what does not:

| Layer | Catches | Misses |
|---|---|---|
| Daily disk-error check (every host) | errors the kernel found on a filesystem (root drive too), and disk read/write errors; alerts through `system_alert_to` | damage the kernel never read |
| ext4 drives in `drives` turn read-only on damage | damage spreading through further writes | the damage already done |
| [SMART](#drive-damage-and-wear) and the Scrutiny stack | a hard drive or SSD wearing out | USB flash sticks and SD cards, which have no SMART |
| Encrypted folders ([encryption.md](./encryption.md)) | a changed block reads as an error, not as wrong data | a block of zeros, a file's size |
| Backups: daily snapshots, and a weekly check reading 5% of the repository | a lost or damaged file, restored from an older snapshot | a file damaged longer ago than the oldest snapshot kept |

**Silent rot** (a drive returning a file's content changed, with no error) is not seen by ext4 or the daily check. A
[btrfs](#btrfs) drive finds it. Immich also re-hashes its original photos and videos each night and lists a mismatch
under Administration → Maintenance. restic keeps the good copy of a file that rots unread, because it does not read a
file whose size and times are unchanged.

On a cheap or worn drive:

- **Vet it first:** SMART and a read-only scan ([below](#drive-damage-and-wear)), and a long write test for a drive that
  may be SMR. Never give it the `backup` role or the only copy of anything.
- **Power is the usual cause** of a damaged filesystem on a bus-powered host: a drive that drops off USB mid-write. Use a
  powered hub or dock for more than one drive.
- **Keep free space:** a full drive makes apps fail mid-write (and flash wears faster when full). Keep a USB stick or SD
  card for data that a backup or a rebuild can replace.

## btrfs

Recommended for a drive that holds files you cannot replace: the `primary` drive (photos, Copyparty files). Set
`fstype: btrfs` on its `drives` entry after [formatting it](#preparing-a-drive), or [move an ext4 drive](#move-an-ext4-drive-to-btrfs).

**What it adds over ext4.** ext4 checks its own structure (journal, directories) but stores no checksum of what is in
a file, so a drive that returns wrong bytes without an error hands them to the app. btrfs stores a checksum of every
4 KB block. A read that no longer matches fails with an error naming the file, instead of returning bad data. A
**monthly scrub** reads every block, so a file nobody opens is checked too. btrfs keeps two copies of its own structure
and repairs one from the other. It never overwrites in place, so a power cut leaves the old or the new version of a
block, not half of each.

**What it does not do:**

- **It finds a bad file; it does not fix it.** One drive holds one copy of each file. [Restore that file](./troubleshooting.md#a-filesystem-reported-errors)
  from the backup. btrfs tells you a file went bad; only the backup gets it back.
- It does not stop a drive dying: SMART, power and backups still matter.

**What the deploy sets up:** Debian's `btrfsmaintenance` scrubs every btrfs drive in `drives` on the 1st of each month
(`systemctl list-timers btrfs-scrub`). The daily disk check alerts on what a scrub or a read found, from the kernel log
and from btrfs's error counters (`sudo btrfs device stats <mount>`), which stay set until cleared.

**Differences from ext4:**

- **Free space:** `sudo btrfs filesystem usage <mount>`. `df` can show space a write cannot use. Keep 10 GB or more free.
- **Never run `btrfs check --repair`**, the habit from ext4's `fsck -y`: btrfs's own docs say to use it only on a developer's advice.
  A drive that will not mount: [troubleshooting](./troubleshooting.md#a-drive-will-not-mount).
- Leave quotas off, and put no swapfile on it.

**Keep ext4 for:**

- **The `backup` drive.** restic checksums its own repository, and the weekly check reads it.
- **A hard drive that holds `fast`.** Databases rewrite their files in place, and btrfs's copy-on-write scatters those
  writes, which slows a hard drive. On an SSD this costs little, so an SSD with `fast` and `primary` can be btrfs.
- **USB sticks, SD cards, and any drive that drops off USB.** A drive that loses writes when power fails can leave btrfs
  unmountable, where ext4 usually mounts again, possibly with damage it cannot see. Fix the power first ([below](#drive-damage-and-wear)).
- **Files that are not backed up.** btrfs would only tell you what you lost.

<details>
<summary>How the scrub runs</summary>

`btrfsmaintenance` installs a timer per job; its config is `/etc/default/btrfsmaintenance`, where the deploy sets
`BTRFS_SCRUB_MOUNTPOINTS` (Debian's default period is `monthly`, and its balance, trim and defrag jobs are off). The
scrub reads only used space, at most of the drive's speed: a few hours per TB on a USB hard drive. Each bad block it
finds is logged as `BTRFS warning ... checksum error ... (path: <file>)`. The job itself always ends as succeeded, which is
why the daily check reads the log and the counters instead. Run one now: `sudo btrfs scrub start -B <mount>`, then
`sudo btrfs scrub status <mount>`.

</details>

### Move an ext4 drive to btrfs

Reformatting erases the drive, so its files have to sit somewhere else for a while. Either:

- **On another drive** with room: copy them there, reformat, copy back. Use the steps of [Move one service's data](#move-one-services-data)
  with the stacks stopped, or the full swap in [Adding, replacing or retiring a drive](#adding-replacing-or-retiring-a-drive)
  when the files are moving to a new drive anyway.
- **In the backup**, with no spare space: restore them after reformatting. Anything the backup leaves out (see
  [what is backed up](./backups.md#what-is-backed-up-where)) is lost, so check that first.

The restore path, on the host:

```bash
rp local.check --read-data-subset 100%   # read the whole repository (the later value wins over the profile's 5%); stop on any error
rp local.backup                        # with the stacks stopped, so the newest snapshot holds everything
sudo umount <mount>
sudo mkfs.btrfs -f -L <label> /dev/sdX1           # -f: overwrite the ext4 filesystem
sudo blkid /dev/sdX1                              # the new UUID, for the drives entry
```

Then set the new `uuid` and `fstype: btrfs` in `drives`, run `just deploy storage --limit <host>`, and restore:

```bash
rp local.restore latest --include <mount> --target /    # back to the original paths
```

Run `just deploy` to start the stacks. The next backup reads every file again (new filesystem), which takes longer once.

<details>
<summary>Why not convert in place</summary>

`btrfs-convert` turns ext4 into btrfs without copying, but it needs free space it cannot predict, keeps the old
filesystem as an image until you delete it, and its own docs say a new filesystem and a copy may be better. Recent
versions fixed several conversion bugs that wrote wrong data or left a drive unmountable. A reformat and a copy or
restore uses tools that are tested every day.

</details>

## Drive damage and wear

SMART is the set of health counters built into a drive. Read them on the whole-disk entry, not `-part1` (`ls -l /dev/disk/by-id/` lists the names). The Scrutiny stack graphs them over time.

```bash
sudo smartctl -A -d sat /dev/disk/by-id/<drive>   # -A: attributes; -d sat: through a USB adapter
```

- **Damage:** `Reallocated_Sector_Ct` (5), `Current_Pending_Sector` (197) or `Offline_Uncorrectable` (198) above 0 are sectors the drive could not read. A small, stable count can be kept. A count that keeps rising, new bad blocks after a repair, or a failed `smartctl -t long` mean replace the drive. `UDMA_CRC_Error_Count` (199) points at the cable or USB bridge.
- **Power:** several drives dropping off USB together (`over-current` in `dmesg`) is the usual cause of a corrupt filesystem on a bus-powered host ([troubleshooting.md](./troubleshooting.md#the-backup-drive-disconnected)).
- **Wear (hard drives):** `Load_Cycle_Count` (193) divided by `Power_On_Hours` (9) is the head-parking rate. About 15 an hour or less is normal; the maker's datasheet gives the rated total (often 300,000 to 600,000 on a 2.5" drive). If it is high, `hdparm -B 254` stops aggressive parking. Some USB bridges ignore it.

<details>
<summary>Find and repair bad sectors</summary>

Run these in order. `<drive>` is the name under `/dev/disk/by-id/`.

```bash
# 1. Scan read-only, drive unmounted (hours on 2 TB; systemd-run survives SSH ending). Never use -w, which overwrites.
#    Each number in bad.txt is a 4 KiB block counted from the start of the whole disk.
sudo systemd-run --unit=scan /usr/sbin/badblocks -b 4096 -sv -o /var/tmp/bad.txt /dev/disk/by-id/<drive>
journalctl -u scan -f                                   # progress

# 2. Find the files the bad blocks hit: mount read-only and read everything.
sudo mount -o ro /dev/disk/by-id/<drive>-part1 /mnt/check
sudo find /mnt/check -xdev -type f -exec cat {} + >/dev/null   # an unreadable file prints its path
# Restore those files from backup. A clean pass proves every file reads, not that its content is right:
# compare `sha256sum` lists with a second copy, and test archives with `7z t` or `unzip -t`.

# 3. Overwrite each bad block no file needs (drive unmounted; the block's content is lost, the drive remaps it).
sudo dd if=/dev/zero of=/dev/disk/by-id/<drive> bs=4096 seek=<block> count=1 oflag=direct conv=notrunc
sudo e2fsck -fn /dev/disk/by-uuid/<uuid>                # ext4: a block outside every file can hold metadata
sudo smartctl -t long /dev/disk/by-id/<drive>           # hours; a pass means the whole surface reads
```

Then keep watching the counters, and keep nothing on a drive with defects that exists nowhere else ([backups.md](./backups.md)).

</details>

## Checking a drive over USB

A USB-to-SATA bridge hides the drive from the kernel's temperature driver, so read the temperature through SMART (attribute 194; Scrutiny reads the same data). Some enclosures do not pass SMART through at all.

```bash
sudo smartctl -d sat -a /dev/sdX   # -a: everything SMART reports
```

<details>
<summary>Bridge quirks, waking a sleeping drive, temperature</summary>

- **Long self-tests** (`smartctl -t long`) can abort with "Aborted by host" through some bridges. A read-only `badblocks` scan is the alternative.
- **Sleeping drive:** a plain `smartctl -A` spins it up. `smartctl -n standby -A` skips a drive that is asleep.
- **`unsupported field in scsi command`:** the bridge's pass-through is broken. Set a `usb-storage.quirks` kernel option for it, applied at boot (see smartmontools' USB page).
- **Temperature:** a hard drive in a closed enclosure can run near the maker's limit; a fan lowers it by 10 to 15 °C. To pause a job started with `systemd-run --unit=<name>` while it cools, `systemctl freeze` and `thaw` that unit (stopping it kills it).

</details>
