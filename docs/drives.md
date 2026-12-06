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
   sudo apt install btrfs-progs                                   # once, for mkfs.btrfs
   sudo mkfs.btrfs -L <label> /dev/sdX1                           # btrfs (fstype: btrfs); or, for ext4:
   sudo mkfs.ext4 -L <label> -m 0 /dev/sdX1                       # -m 0: no root reserve (see Reserved space)
   ```

   Which one: [btrfs](#btrfs).

5. **Read the UUID** with `sudo blkid /dev/sdX1` (`lsblk` can lag) and put it in the `drives` entry.
   With `usb_automount_enabled`, the host may have mounted the new filesystem already: `sudo umount /run/media/system/<label>`
   once the deploy has added it to fstab.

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

**Got a "Disk errors on <host>" alert?** Follow [a filesystem reported errors](./troubleshooting.md#a-filesystem-reported-errors).
Alerts go nowhere until `system_alert_to` names a destination ([alerts](./operate.md#alerts)). To test the check, run
`just disks <host>`, or the full check: `sudo /opt/services/scripts/disk-check.sh /opt/services/scripts/alert.sh /opt/services/scripts/profiles.yaml`. It prints `No filesystem or disk errors.`
when all is well.

What protects the data from a drive that goes bad, and what does not:

| Layer | Catches | Misses |
|---|---|---|
| Daily disk check, 07:30 (every host) | filesystem errors the kernel recorded (root drive too) and disk read errors. It repairs damaged btrfs files from the local backup, and alerts every day until what it cannot fix is fixed | damage in a file nothing has read |
| ext4 drives in `drives` mount with `errors=remount-ro` | damage spreading through further writes | the damage already done |
| [btrfs](#btrfs) with a monthly scrub | a file whose content changed on the drive, within a month | a file not in the backup, which it cannot repair |
| [SMART](#drive-damage-and-wear) and the Scrutiny stack | a hard drive or SSD wearing out | USB flash sticks and SD cards, which have no SMART |
| Backups ([backups.md](./backups.md)) | a lost or damaged file, restored from a snapshot | files not in the backup. The local repository is one drive, and the cloud holds no photos by default |

**Silent rot** is a drive handing back a file's content changed, with no error. On ext4 drives and the root drive
nothing finds it. A btrfs drive finds it when the file is next read or at the monthly scrub. Immich also re-checks its
original photos and videos each night and lists a mismatch under Administration → Maintenance; it sends no alert.

On a cheap or worn drive, vet it first (SMART and a read-only scan, [below](#drive-damage-and-wear), and a long write
test for a drive that may be SMR), and never give it the `backup` role or the only copy of anything.

## btrfs

Recommended for the drive that holds files you cannot replace: the `primary` drive (photos, Copyparty files). Set
`fstype: btrfs` on its `drives` entry after [formatting it](#preparing-a-drive), or [move an ext4 drive](#move-an-ext4-drive-to-btrfs).

**What it adds over ext4.** ext4 cannot tell when a drive hands back wrong bytes. btrfs keeps a checksum of every
block of every file:

- Opening a damaged file fails with an I/O error instead of returning bad data.
- A monthly scrub reads every file, so damage in a file nobody opens is found too, and logged with the file's name.
- A power cut leaves the old or the new version of a block, never half of each.

**A damaged file is repaired from the backup.** One drive holds one copy of each file, so btrfs can only find the
damage. The daily disk check then puts the file's copy from the newest local backup in its place, checks it, and
alerts with what it repaired. restic still has the good copy: it does not re-read a file that has not changed, and
btrfs refuses to hand it a damaged block. A file the backup does not hold (new since the last backup, or outside
the backup) cannot be repaired; the alert lists it. `just disks <host>` shows each drive's state and those files.

**What the deploy sets up:** Debian's `btrfsmaintenance` scrubs every btrfs drive in `drives` on the 1st of each month
(`systemctl list-timers btrfs-scrub`).

**Differences from ext4:**

- **Free space:** read it with `sudo btrfs filesystem usage <mount>`; `df` can show space a write cannot use. Keep 10 GB or more free.
- **Repairs:** never run `btrfs check --repair` ([what to do instead](./troubleshooting.md#a-drive-will-not-mount)).
- **Checksums off:** never add `nodatacow` to `options` or run `chattr +C`; either turns the checksums off for those files.
- Leave quotas off, and put no swapfile on it.

**Keep ext4 for:**

- **The `backup` drive.** restic checksums its own repository; the weekly check reads a random 5% of it. Read all of it
  now and then: `rp local.check --read-data-subset 100%`.
- **A hard drive that holds `fast`.** Databases rewrite their files in place, which btrfs scatters across a hard drive.
  An SSD does not mind, so an SSD with `fast` and `primary` can be btrfs.
- **USB sticks, SD cards, and a drive that drops off USB.** A drive that loses writes in a power cut can leave btrfs
  unmountable, where ext4 usually mounts again with damage it cannot see. Fix the [power](#drive-damage-and-wear) first.
- **Files that are not backed up.** btrfs would only tell you what you lost.

<details>
<summary>How the scrub runs</summary>

`btrfsmaintenance` keeps its settings in `/etc/default/btrfsmaintenance`. The deploy sets `BTRFS_SCRUB_MOUNTPOINTS`;
Debian's defaults scrub monthly and leave the balance, trim and defrag jobs off. The scrub reads only used space: a few
hours per TB on a USB hard drive, so on a large drive it can overlap the 02:00 backup. Each bad block it finds is logged
as `BTRFS warning ... checksum error ... (path: <file>)` and counted in `sudo btrfs device stats <mount>`. The job
always ends as succeeded, so the daily check reads the log and the counters instead, and clears the counters once it
has repaired every damaged file on the drive. Run one now:
`sudo btrfs scrub start -B <mount>` (`-B`: wait, then print a summary).

</details>

### Move an ext4 drive to btrfs

Reformatting erases the drive, so its files sit somewhere else meanwhile:

- **On another drive with room** (any drive): stop the backup timers (below) and the stacks that use the drive, copy its
  files there with `sudo rsync -aHAX <mount>/ <other>/<folder>/` ([flags](./operate.md#rare-commands)), unmount it
  ([detach a drive](#detach-a-drive), steps 2 and 3), reformat with the `mkfs.btrfs` line below, set `fstype: btrfs`,
  `just deploy storage --limit <host>`, copy back, `just deploy '' --limit <host>`. When the files are moving to a new
  drive anyway, follow [adding, replacing or retiring a drive](#adding-replacing-or-retiring-a-drive) and format the
  new one btrfs.
- **In the backup**, for a drive that holds only `primary`. A drive with `fast` holds databases that the backup has
  only as dumps: use the other way. Files the backup leaves out ([what is backed up](./backups.md#what-is-backed-up-where))
  are lost.

With an [encrypted folder](./encryption.md) on the drive, run `just lock <host>` first, so a copy carries only the
encrypted files. The backup holds the unlocked files: on the backup way, [set up each folder again](./encryption.md#set-up-a-folder)
after `just deploy storage` and unlock it before the restore.

The backup way, on the host (`rp` is the alias from [running restic by hand](./backups.md#running-restic-by-hand)):

```bash
rp local.check --read-data-subset 100%        # read the whole repository; stop on any error
sudo systemctl start backup-local             # a backup now, with the stacks running (the dumps need them)
rp local.snapshots --latest 1                 # note this snapshot's ID
sudo systemctl stop backup-local.timer backup-cloud.timer backup-check.timer   # none runs on a half-restored drive; the next deploy starts them
# then stop the stacks that use the drive: docker compose down in each /opt/services/<stack>
sudo systemctl stop mnt-<name>.automount mnt-<name>.mount   # unmount; <name> as in systemctl list-units 'mnt-*'
sudo apt install btrfs-progs                  # once, for mkfs.btrfs
sudo mkfs.btrfs -f -L <label> -U <uuid> /dev/sdX1   # -f: overwrite the ext4 filesystem; -U: keep the uuid in its drives entry
```

Keeping the uuid keeps fstab right, and keeps the USB automount from taking the drive as a new one. Set `fstype: btrfs` in
`drives` (and drop `reserved_percent`: ext4 only), run `just deploy storage --limit <host>`, then restore and start the stacks:

```bash
sudo resticprofile -c /opt/services/scripts/profiles.yaml local.restore <ID> --no-cache --include <mount> --target /   # the ID noted above; sudo: files of every owner
just deploy '' --limit <host>                  # from your computer
```

The next backup reads every file again (a new filesystem), so it takes longer once. Converting in place
(`btrfs-convert`) is not used: its own docs suggest a new filesystem and a copy instead.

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
