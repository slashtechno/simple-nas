# Drive health

How a server notices a failing drive or a damaged file, and what to do about it. A check runs every morning on every server, and there is nothing to switch on. To get its findings on your phone, set `system_alert_to` ([alerts.md](./alerts.md)). Without that, look at `just disks <server>` now and then.

## How it works

A drive can fail as a whole, or damage a single file without any error. The second kind is only noticed if something kept a checksum of the file. The btrfs filesystem does that, and ext4 does not.

```mermaid
flowchart LR
  S["Monthly scrub<br/>reads every file on btrfs drives"] --> K["Errors that Linux recorded"]
  D["Drives and filesystems in daily use"] --> K
  K --> C["Daily check, 07:30"]
  F["How full each drive is"] --> C
  C --> R["Repairs damaged files<br/>from the local backup"]
  C --> A["Alert: drive problems"]
```

- The **scrub** reads everything on a btrfs drive once a month and compares it with the checksums.
- The **daily check** collects the errors. It replaces a damaged file on a btrfs drive with the copy from the newest local backup, if the file has not changed since that backup.
- The local backup has checksums of its own, and is [checked every month](./backups.md#backup-check-failed).

Nothing warns you when a file is deleted or overwritten by mistake. For that, you have the [older snapshots](./recover.md#1-restore-files-or-a-folder).

The [Scrutiny](../ansible/stacks/scrutiny/README.md) app adds a history of each drive's own health counters, and can warn you before a drive fails.

## Check a host's drives

```bash
just disks pinas   # recorded errors, damaged files, this week's alerts, and when the checks run; changes nothing
```

To run the daily check now, including its repairs and alert, use this on the server:

```bash
sudo /opt/stacks/scripts/disk-check.sh   # "No full drive, filesystem or disk errors." means all is well
```

## Choose btrfs or ext4

Use **btrfs** for a drive with data you care about, because only btrfs notices damaged files. This matters most for cheap USB sticks.

Use **ext4** for:

- The `backup` drive. restic already keeps checksums of everything it stores.
- A hard drive with the role `fast`. btrfs scatters the pieces of a database across the drive, which makes a hard drive slow.

If the power fails, a btrfs drive that loses its last writes may refuse to mount at all, while ext4 would mount with damage that you don't see. Keep a backup either way.

On a btrfs drive:

- Keep 10 GB free. Read the free space with `sudo btrfs filesystem usage <mount>`, because `df` can show space that can't be used.
- **Never run `btrfs check --repair`.** It can make the damage worse.
- Don't use the mount option `nodatacow` or `chattr +C`, which turn the checksums off.
- Don't turn on quotas or put a swap file on it.

To change an ext4 drive, see [Move an ext4 drive to btrfs](./drives.md#move-an-ext4-drive-to-btrfs).

## Check a drive that has no checksums

On an ext4 data drive, you can use the backup to look for damage. The backup normally skips a file whose size and dates have not changed. Make it read every file, and then list the files whose content is different although nothing wrote to them. This takes as long as a first backup. It uses the short name [`rp`](./recover.md#before-you-start).

```bash
# --uid and -p: run as you, with permission to read every file, as the backup job does; --wait: until it ends
# --force: read every file
sudo systemd-run --unit=backup-forced --collect --wait --uid=$USER -p AmbientCapabilities=CAP_DAC_READ_SEARCH \
  resticprofile -c /opt/stacks/scripts/profiles.yaml local.backup --force
rp local.snapshots --latest 2                 # the IDs of the two newest snapshots: the one before, and this one
rp local.diff <older-id> <newer-id> | grep '^M?'   # M?: the content changed, and nothing else did
```

[Restore](./recover.md#1-restore-files-or-a-folder) each listed file from the older snapshot, before that one is deleted. In an [encrypted folder](./encryption.md), a damaged file can't be read at all, so the backup [ends with exit 3](./backups.md#a-job-ends-with-exit-3) and names it.

## Run a scrub now

```bash
sudo btrfs scrub start -B <mount>     # -B: wait, then print a summary
```

The next daily check repairs what the scrub found.

## Defragment a btrfs drive

On btrfs, a file that is changed a little at a time, such as a database, ends up in many pieces and can take more space than its size. A weekly job writes such files out again in one piece. You only need to run it yourself when a drive fills up quickly:

```bash
sudo systemctl start --no-block btrfs-defrag.service   # --no-block: return at once
journalctl -fu btrfs-defrag                            # -f: follow its log
```

## Read a drive's SMART counters

Hard drives and SSDs count their own errors, which is called SMART. USB sticks and SD cards don't have it, and some USB enclosures don't pass it on. Find the drive's name with `ls -l /dev/disk/by-id/`, and use the one without `-part1`.

```bash
sudo apt install smartmontools                    # needed once
sudo smartctl -A -d sat /dev/disk/by-id/<drive>   # -A: the counters; -d sat: through a USB adapter
```

| Counter | Meaning |
|---|---|
| `Reallocated_Sector_Ct` (5), `Current_Pending_Sector` (197), `Offline_Uncorrectable` (198) | Places on the disk that could not be read. A small number that stays the same is fine. If it goes up, replace the drive. |
| `UDMA_CRC_Error_Count` (199) | Errors in the cable or the USB adapter, and not in the disk. |
| `Temperature_Celsius` (194) | A hard drive in a closed enclosure can get close to its limit. |

## Vet a used drive

Do this before you put data on a used or cheap drive. Even if it passes, don't give it the role `backup` or the only copy of anything.

Look at its [SMART counters](#read-a-drives-smart-counters), then read its whole surface with the drive unmounted. Each test takes hours.

```bash
# systemd-run: goes on after you log out. -b 4096: the block size. -sv: show progress. -o: where to write the bad blocks
# This only reads. Never add -w, which erases the drive.
sudo systemd-run --unit=scan /usr/sbin/badblocks -b 4096 -sv -o /var/tmp/bad.txt /dev/disk/by-id/<drive>
journalctl -u scan -f                           # its progress
sudo smartctl -t long /dev/disk/by-id/<drive>   # the drive's own test; replace the drive if it fails
```

If the scan finds bad blocks or the drive's own test fails, don't use the drive for data. Some USB adapters interrupt the drive's own test ("Aborted by host"). The scan is enough then.

## If it breaks

The alert "drive problems" comes every morning until the cause is gone. It contains one or more of these messages.

### `<mount> is not mounted`

The drive is missing or can't be mounted. See [Paths on a drive hang](./drives.md#paths-on-a-drive-hang-for-30-seconds-then-fail-with-no-such-device), and if the drive is plugged in, [A drive will not mount](#a-drive-will-not-mount).

### `<mount> is <N>% full`

The drive is at least 90% full. Run `sdu <mount>` on the server to see what fills it.

- **A btrfs drive:** [defragment it](#defragment-a-btrfs-drive) if it filled up within the last week.
- **The backup drive:** old snapshots are deleted only as they expire. Lower `restic_local_keep` to keep fewer.
- **The root drive:** look at Docker's images with `docker system df`.

### `A USB device disconnected since the last check`

A drive was disconnected while it was in use. If you unplugged it or switched it off, [detach it](./drives.md#detach-a-drive) first next time. If nobody did, the cable or the power supply is probably at fault ([a drive drops out](./drives.md#a-drive-drops-out-or-its-writes-time-out-and-it-turns-read-only)). Then [check the drives](#check-a-hosts-drives) for damage.

### `<N> disk errors on <drives> in the kernel log since the last check`

Linux had trouble reading or writing a drive. If the alert says nothing about a filesystem or a file, nothing needs repair, but the drive, its cable or its power may be failing. Find out which drive it is, then read its [SMART counters](#read-a-drives-smart-counters) and check its [power](./drives.md#a-drive-drops-out-or-its-writes-time-out-and-it-turns-read-only).

```bash
lsblk -o NAME,MODEL,SERIAL,MOUNTPOINT   # the names can change after a reboot
```

### `Repaired <N> damaged files from the backup`

Nothing was lost, and there is nothing to repair. If this happens again with the same drive, it is failing. Read its SMART counters and plan to replace it.

### `<N> damaged files are not in the local backup, or changed since it, and need you`

The check could not repair these files. `just disks pinas` lists all of them. For each file, stop the app that uses it, and then [restore it](./recover.md#1-restore-files-or-a-folder) from an older snapshot, replace it with another copy, or delete it. The file disappears from the list at the next check.

The same message appears if the backup could not be read, for example because its drive was missing or a backup was running. The next check tries again.

A path with `.<name>.gocryptfs` in it is in an encrypted folder that was locked. Unlock the folder, and the next check repairs the file. To see the file's real name:

```bash
# the path after .<name>.gocryptfs/, then the unlocked folder's path
echo '<encrypted path>' | sudo gocryptfs-xray -decrypt-paths /run/gocryptfs<unlocked folder>.sock
```

### `btrfs on <mount> has recorded errors ... and the kernel log names no damaged file, so a scrub started`

The drive had errors, but it is not known which files are affected. The scrub finds out, and the next check repairs them. You don't need to do anything. If the message tells you to run a scrub instead, it could not start, so [run it yourself](#run-a-scrub-now).

### `btrfs on <mount> had recorded errors ...; a scrub read every block and found no damage`

No file is damaged. This usually happens when a USB drive was disconnected while it was writing. If it comes back, check the drive's [power](./drives.md#a-drive-drops-out-or-its-writes-time-out-and-it-turns-read-only) and [SMART counters](#read-a-drives-smart-counters).

### `btrfs on <mount> has recorded errors again ... since a scrub found it clean`

Reads or writes keep failing, without damage to a file so far. A loose cable or weak power is the most common cause. Check the drive's [power](./drives.md#a-drive-drops-out-or-its-writes-time-out-and-it-turns-read-only) and [SMART counters](#read-a-drives-smart-counters).

### `btrfs on <mount> has recorded errors ..., and a scrub found <N> it could not fix in no file the kernel log names`

The filesystem itself is damaged. Copy anything newer than the last backup to another drive, then follow [the steps for a btrfs drive that will not mount](#a-drive-will-not-mount). `sudo btrfs scrub status <mount>` shows the details.

### `<partition> has recorded <N> filesystem errors`

An ext4 filesystem is damaged. Linux makes it read-only to prevent more damage, so apps can't write to it.

1. Read the drive's [SMART counters](#read-a-drives-smart-counters) to see if the drive itself is failing. `sudo dmesg | grep -iE "I/O error|EXT4-fs"` shows which drive it is.
2. Unmount it ([detach it](./drives.md#detach-a-drive), steps 1 to 3), then follow steps 2 to 4 for an ext4 drive in [A drive will not mount](#a-drive-will-not-mount).
3. Run a backup and [compare it with the one before](./backups.md#inspect-a-snapshot). Restore the files that the repair removed or emptied from the older snapshot.

If it is the root drive, reboot instead, and Linux repairs it as it starts. Look at two things first: the last number in the drive's `/etc/fstab` line must be 1, and the kernel command line should have `fsck.repair=yes`, as it does on Raspberry Pi OS. Without that option, the server may stop and wait for an answer on its screen.

```bash
grep ' / ' /etc/fstab; cat /proc/cmdline
```

### A drive will not mount

On an **ext4** drive, `systemctl status mnt-<name>.mount` says `probably corrupted filesystem`, and `sudo dmesg | grep EXT4` shows `error loading journal`. This usually happens after a USB drive was disconnected while it was writing.

1. Stop the apps that use the drive, with `docker compose down` in their folders under `/opt/stacks`. Until you do, they may write to the root drive instead.
2. Look at the damage, then repair it. The repair can lose the last things written before the drive failed.

   ```bash
   sudo e2fsck -fn /dev/disk/by-uuid/<uuid>   # -f: check even if it looks clean; -n: change nothing
   sudo e2fsck -fy /dev/disk/by-uuid/<uuid>   # -y: repair everything
   ```

3. Mount it and look at the files.

   ```bash
   sudo systemctl reset-failed mnt-<name>.mount mnt-<name>.automount   # let systemd try again
   sudo systemctl restart mnt-<name>.automount
   ls <mount>
   ```

4. Start the apps.

   ```bash
   just unlock pinas              # only if the drive has encrypted folders
   just deploy '' --limit pinas
   ```

If apps wrote to the root drive in the meantime, those files are hidden under the mount point. To see and remove them, unmount the drive again ([detach it](./drives.md#detach-a-drive), steps 1 to 3). Afterwards, start `mnt-<name>.automount` and deploy.

On a **btrfs** drive, the log may show `parent transid verify failed`, usually after a power cut. The filesystem can't be repaired, but you can often still copy files from it:

1. Stop the apps that use the drive, as above.
2. Mount it read-only, and copy anything newer than the last backup to another drive. These copies may be damaged, because the checksums are not checked.

   ```bash
   sudo mkdir -p /mnt/rescue
   sudo mount -o ro,rescue=all /dev/disk/by-uuid/<uuid> /mnt/rescue   # ro: read-only; rescue=all: mount despite the damage
   sudo umount /mnt/rescue                                            # when you have your copies
   ```

3. Do steps 1 and 2 of [Replace a lost drive](./recover.md#3-replace-a-lost-drive), which stop the backups and unmount the drive. If it is the backup drive, only [detach it](./drives.md#detach-a-drive) (steps 1 to 3).
4. Format it again with the same UUID, so that its entry in `drives` stays correct. **This erases the drive.**

   ```bash
   sudo wipefs -a /dev/sdX1                         # remove the old filesystem, or mkfs may refuse its UUID
   sudo mkfs.btrfs -L <label> -U <uuid> /dev/sdX1   # -U: the UUID the drive has in `drives`
   ```

5. For a data drive, go on with `just deploy storage --limit pinas` in step 3 of [Replace a lost drive](./recover.md#3-replace-a-lost-drive). There is nothing to prepare or to change in `drives`. Then do the steps after it, which restore the files. For the backup drive, deploy everything and [run the first backup](./backups.md#switch-backups-on).
