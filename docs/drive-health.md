# Drive health

What notices a failing drive or a damaged file, and what to do about each report. No switch: the daily check runs on every host, the scrub on every btrfs drive in `drives`, and SMART history is the [Scrutiny](../ansible/stacks/scrutiny/README.md) stack. The check alerts through `system_alert_to` ([alerts.md](./alerts.md)); with it unset, a finding reaches only the journal.

## How it works

A drive fails in two ways. It reports an error, which the kernel logs and the filesystem counts. Or it hands back changed bytes with no error, which only a checksum catches: btrfs keeps one for every block, ext4 and the root drive keep none.

```mermaid
flowchart LR
  E["ext4 error count"] --> C
  K["kernel log, last 25 hours"] --> C
  B["btrfs error counters"] --> C
  S["monthly scrub reads every btrfs file"] --> K
  C["daily check, 07:30"] --> R["damaged btrfs file: put back from the newest local backup"]
  C --> A["alert: Disk errors on host"]
  M["SMART counters"] --> SC["Scrutiny"] --> A2["its own alert"]
```

The check repairs a file only when the backup's copy has the same size and time, so nothing goes back to an older version unasked. One drive holds one copy of each file, so btrfs alone can find damage but not fix it.

## Check a host's drives

```bash
just disks pinas   # each filesystem's recorded errors, the damaged files not yet repaired, and the next scrub; changes nothing
```

To run the daily check now, with its repair and alert, on the host:

```bash
sudo /opt/services/scripts/disk-check.sh /opt/services/scripts/alert.sh /opt/services/scripts/profiles.yaml
```

It prints `No filesystem or disk errors.` when all is well.

## Choose btrfs or ext4

Use btrfs (`fstype: btrfs`) for the drive with files you cannot replace, usually `primary`. Format a new drive that way ([prepare a drive](./drives.md#prepare-a-drive)) or [move an ext4 drive](./drives.md#move-an-ext4-drive-to-btrfs). What it adds:

- Opening a damaged file fails with an I/O error instead of returning bad data, so restic never backs up the damage and the backup keeps the good copy.
- The scrub reads every file, so damage in a file nobody opens is found within a month and logged with the file's name.
- A power cut leaves the old or the new version of a block, never half of each.

Keep ext4 for:

- The `backup` drive. restic checksums its own repository and the weekly check reads a sample; read all of it now and then with `rp local.check --read-data-subset 100%` ([`rp`](./recover.md#before-you-start)).
- A hard drive that holds `fast`. Databases rewrite files in place, which btrfs scatters across a hard drive. An SSD does not mind.
- USB sticks, SD cards and a drive that drops off USB. A drive that loses writes in a power cut can leave btrfs unmountable, where ext4 usually mounts again with damage it cannot see. Fix the power first.
- Files that are not backed up. btrfs would only tell you what you lost.

On a btrfs drive:

- Read free space with `sudo btrfs filesystem usage <mount>`; `df` can show space a write cannot use. Keep 10 GB free.
- Never run `btrfs check --repair`.
- Never add `nodatacow` to `options` or run `chattr +C`: both turn the checksums off.
- Leave quotas off and put no swapfile on it.

## Run a scrub now

```bash
sudo btrfs scrub start -B <mount>     # -B: wait, then print a summary
systemctl list-timers 'btrfs-scrub*'  # when the monthly one runs next
```

The next morning's check repairs what the scrub found.

## Read a drive's SMART counters

SMART is the set of health counters inside a hard drive or SSD. USB sticks and SD cards have none. Read the whole-disk entry, not `-part1` (`ls -l /dev/disk/by-id/` lists the names).

```bash
sudo smartctl -A -d sat /dev/disk/by-id/<drive>   # -A: the counters; -d sat: through a USB adapter (-a: everything)
```

| Counter | Meaning |
|---|---|
| `Reallocated_Sector_Ct` (5), `Current_Pending_Sector` (197), `Offline_Uncorrectable` (198) | Sectors the drive could not read. A small, stable count can stay. A rising count, new bad blocks after a repair, or a failed `smartctl -t long` mean replace the drive |
| `UDMA_CRC_Error_Count` (199) | The cable or USB bridge, not the disk |
| `Load_Cycle_Count` (193) divided by `Power_On_Hours` (9) | How often a hard drive parks its heads. Up to about 15 an hour is normal; the datasheet gives the rated total. `hdparm -B 254` stops aggressive parking, where the bridge passes it on |
| `Temperature_Celsius` (194) | The only temperature reading behind a USB bridge. A hard drive in a closed enclosure can run near its limit; a fan lowers it by 10 to 15 °C |

## Vet a used drive

Do this before a cheap, used or worn drive holds data, and never give such a drive the `backup` role or the only copy of anything. Read its [SMART counters](#read-a-drives-smart-counters), then scan it. `<drive>` is the name under `/dev/disk/by-id/`. A drive that may be SMR (shingled) also needs a long write test: write 100 GB in one run and watch whether the speed collapses.

1. Scan read-only, with the drive unmounted. It takes hours on 2 TB. Never add `-w`, which overwrites.

   ```bash
   # systemd-run: keeps going after SSH ends. -b 4096: count in 4 KiB blocks. -sv: show progress. -o: write the bad block numbers here
   sudo systemd-run --unit=scan /usr/sbin/badblocks -b 4096 -sv -o /var/tmp/bad.txt /dev/disk/by-id/<drive>
   journalctl -u scan -f   # progress
   ```

   To pause the scan while a hot drive cools, `sudo systemctl freeze scan` and `thaw`; stopping the unit kills it.

2. On a drive that holds files, find the ones the bad blocks hit: mount read-only and read everything.

   ```bash
   sudo mount -o ro /dev/disk/by-id/<drive>-part1 /mnt/check
   sudo find /mnt/check -xdev -type f -exec cat {} + >/dev/null   # an unreadable file prints its path
   ```

   Restore those files from a backup. A clean pass proves every file reads, not that its content is right.

3. Overwrite each bad block no file needs, with the drive unmounted. The block's content is lost and the drive remaps it. Each number in `bad.txt` is a 4 KiB block counted from the start of the whole disk.

   ```bash
   # seek=<block>: where to write. count=1: one block. oflag=direct: skip the cache. conv=notrunc: change nothing else
   sudo dd if=/dev/zero of=/dev/disk/by-id/<drive> bs=4096 seek=<block> count=1 oflag=direct conv=notrunc
   sudo e2fsck -fn /dev/disk/by-uuid/<uuid>        # ext4: a block outside every file can hold metadata
   sudo smartctl -t long /dev/disk/by-id/<drive>   # hours; a pass means the whole surface reads
   ```

Then keep watching the counters.

## Limits

- Damage in a file nothing has read is found only on btrfs, at the next scrub.
- On ext4 and the root drive nothing finds changed bytes. Immich re-checks its original photos and videos each night and lists a mismatch under Administration, Maintenance; it sends no alert.
- A damaged file that is new since the last backup, or outside it, cannot be repaired. The local backup is one drive, and the cloud holds no photos unless you add them ([backups.md](./backups.md)).
- Some USB enclosures pass no SMART data at all.

## If it breaks

The alert "Disk errors on `<host>`" repeats every morning until its cause is gone. Its text is one or more of these.

### `<N> disk errors in the kernel log since yesterday`

With no filesystem named beside it, the drive, its cable, its USB bridge or its power misbehaved and no filesystem recorded damage. Nothing needs repair. Read the [SMART counters](#read-a-drives-smart-counters) and check the [power](./drives.md#a-backup-jobs-log-says-the-backup-drive-is-not-a-mounted-filesystem). The alert stops a day after the errors do.

### `Repaired <N> damaged files from the backup`

Nothing to do, and nothing was lost: each file had not changed since that backup. A drive that keeps damaging files is failing, so read its SMART counters and plan to replace it.

### `<N> damaged files are not in the local backup, or changed since it, and need you`

`just disks pinas` lists them all. For each: stop the app that uses it, then [restore it by hand](./recover.md#1-restore-files-or-a-folder) from an older snapshot, take it from another copy, or delete it. The counters stay until you clear them, and so does the alert:

```bash
sudo btrfs device stats -z <mount>    # -z: print the counters, then reset them
```

### `btrfs on <mount> has recorded errors ... and the kernel log names no damaged file`

The counters rose but the log entry naming the file is older than a day. [Run a scrub](#run-a-scrub-now) to name the files again.

### `<partition> has recorded <N> filesystem errors`

An ext4 filesystem found damage and is read-only (`errors=remount-ro`), so its apps fail to write. The count stays on the drive until `e2fsck` clears it.

1. `dmesg | grep -iE "I/O error|EXT4-fs"` names the device. Read its SMART counters to see whether the drive itself is failing.
2. Stop the stacks that use it, [unmount it](./drives.md#detach-a-drive) (steps 2 and 3), then check and repair as in [a drive will not mount](#a-drive-will-not-mount), step 2.
3. Run a backup and [look at what changed](./backups.md#inspect-a-snapshot): a file the repair emptied or moved to `lost+found` shows as modified or removed. Restore those from an older snapshot.

For the root drive, reboot. The boot-time check repairs it when the last field of its `/etc/fstab` line is 1 and the kernel command line has `fsck.repair=yes`, as on Raspberry Pi OS. Without `fsck.repair=yes` the boot stops at a prompt on the screen.

```bash
grep ' / ' /etc/fstab; cat /proc/cmdline
```

### A drive will not mount

`systemctl status mnt-<name>.mount` says `probably corrupted filesystem` and `dmesg | grep EXT4` shows `error loading journal`, usually after the drive dropped off USB mid-write. Containers that start meanwhile write to the root drive.

1. Stop the stacks that use the drive (`docker compose down` in their folders under `/opt/services`).
2. Check, then repair. The repair discards a journal that fails its checksum, losing the writes since the last good mount.

   ```bash
   sudo e2fsck -fn /dev/disk/by-uuid/<uuid>   # -f: check even if marked clean; -n: change nothing
   sudo e2fsck -fy /dev/disk/by-uuid/<uuid>   # -y: repair, answering yes to every fix
   ```

3. Mount it and look.

   ```bash
   sudo systemctl reset-failed mnt-<name>.mount mnt-<name>.automount   # clear systemd's give-up state
   sudo systemctl restart mnt-<name>.automount
   ls <mount>
   ```

4. Start the stacks with `just deploy '' --limit pinas`. Files they wrote to the root drive meanwhile sit under the mount point: remove them after `sudo umount <mount>`.

A btrfs drive that logs `parent transid verify failed`, or will not mount, lost writes it had confirmed, usually in a power cut. Mount it read-only, copy off anything newer than the last backup (the checksums are skipped, so those copies are unverified), then reformat and restore as in [move an ext4 drive to btrfs](./drives.md#move-an-ext4-drive-to-btrfs), steps 6 to 9.

```bash
sudo mount -o ro,rescue=all /dev/disk/by-uuid/<uuid> /mnt/rescue   # ro: read-only; rescue=all: skip every check that would refuse the mount
```

An exFAT drive has no journal: `fsck.exfat -n /dev/sdX1` only reads, `-y` repairs. For worse damage, [restore from a backup](./recover.md).

### `smartctl` fails through a USB enclosure

- A long self-test (`smartctl -t long`) aborts with "Aborted by host": the bridge cut it off. Use the read-only `badblocks` scan.
- `unsupported field in scsi command`: the bridge's pass-through is broken. Set a `usb-storage.quirks` kernel option for it (smartmontools' USB page lists them).
- A plain `smartctl -A` spins up a sleeping drive; `smartctl -n standby -A` skips one that is asleep.

### Scrutiny shows a failed drive

[Scrutiny's notes](../ansible/stacks/scrutiny/README.md).

<details>
<summary>How the scrub and the check fit together</summary>

Debian's `btrfsmaintenance` runs the scrub on the 1st of each month; the deploy sets `BTRFS_SCRUB_MOUNTPOINTS` in `/etc/default/btrfsmaintenance` and leaves its balance, trim and defrag jobs off. The scrub reads only used space: a few hours per TB on a USB hard drive, so on a large drive it can overlap the nightly backup. It logs each bad block as `BTRFS warning ... checksum error ... (path: <file>)` and counts it in `sudo btrfs device stats <mount>`. The job ends as succeeded whatever it finds, so the daily check (`disk-check.sh`) reads the kernel log and the counters. An app's read of a damaged file logs an inode number, which the check turns into a path. It restores each file with `--verify`, and clears a drive's counters once every damaged file on it is repaired.

</details>
