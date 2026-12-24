# Drive health

What notices a failing drive or a damaged file, and what to do about each report. Switch: none; the daily check runs on every host, and the scrub and the weekly defragment on every btrfs drive in `drives`. Settings: `just settings drive_full`, and `system_alert_to` ([alerts.md](./alerts.md)); unset, a finding reaches only the system log. SMART history is the [Scrutiny](../ansible/stacks/scrutiny/README.md) stack.

## How it works

| What goes wrong | What notices | What fixes it |
|---|---|---|
| A drive dies or drops out | Its errors, in the daily check; the nightly backup stops | [Replace the drive](./recover.md#3-replace-a-lost-drive) |
| A drive returns changed bytes | A checksum, when the block is read: btrfs for files, restic for the local backup, each read in full monthly | The other copy: the daily check puts back a file unchanged since its backup; [the backup stores a damaged piece again](./backups.md#backup-check-failed) from the files still on the data drive; older versions in it are lost |
| A file is deleted or overwritten | Nothing | [An older snapshot](./recover.md#1-restore-files-or-a-folder), while `restic_local_keep` keeps one |
| Both drives are lost | | [The cloud or an offline copy](./recover.md#5-restore-from-the-cloud-or-an-offline-copy), for what it holds |

ext4 and the root drive keep no checksum, so nothing notices changed bytes there. The backup keeps its good copy until it reads the file again, which it does only when the file's size or times change ([check by hand](#check-a-drive-that-has-no-checksums)).

```mermaid
flowchart LR
  E["ext4 error count"] --> C
  K["kernel log since the last check"] --> C
  B["btrfs error counters"] --> C
  S["monthly scrub reads every btrfs file"] --> K
  C -- "counters, no file named" --> S2["one scrub now"] --> K
  C["daily check, 07:30"] --> R["damaged btrfs file: put back from the newest local backup"]
  C --> A["alert: host: drive problems"]
  M["SMART counters"] --> SC["Scrutiny"] --> A2["its own alert"]
```

## Check a host's drives

```bash
just disks pinas   # recorded errors, damaged files not yet repaired, and the last and next run of the daily check, scrub and defragment; changes nothing
```

To run the daily check now, with its repair and alert, on the host:

```bash
sudo /opt/stacks/scripts/disk-check.sh
```

It prints `No full drive, filesystem or disk errors.` when all is well.

## Choose btrfs or ext4

Use btrfs (`fstype: btrfs`) for every data drive with files you want back, a cheap USB stick most of all: cheap flash is what returns changed bytes. Format a new drive that way ([prepare a drive](./drives.md#prepare-a-drive)) or [move an ext4 drive](./drives.md#move-an-ext4-drive-to-btrfs). A `backup` drive stays ext4: restic checksums its own repository.

ext4 is right for a hard drive that holds `fast`: databases rewrite files in place, which btrfs scatters across a hard drive. On a drive that loses writes in a power cut, btrfs can fail to mount where ext4 mounts again with damage it cannot see; with a backup, the loud failure is the one to want ([A drive will not mount](#a-drive-will-not-mount)).

On a btrfs drive, keep 10 GB free and read free space with `sudo btrfs filesystem usage <mount>` (`df` can show space a write cannot use). Never run `btrfs check --repair`, and never add `nodatacow` to `options` or run `chattr +C`: both turn the checksums off. Leave quotas off and put no swapfile on it.

## Check a drive that has no checksums

A forced backup reads every backed-up file again, and restic marks each one whose bytes changed while its size and times did not. It takes as long as a first backup ([`rp`](./recover.md#before-you-start)).

```bash
rp local.snapshots --latest 1                 # note the newest snapshot's ID
# As the backup job runs it: --uid: your user, the Ansible one; -p: with the capability to read root-only files; --wait: until it ends
# --force: read every file, not only the changed ones
sudo systemd-run --unit=backup-forced --collect --wait --uid=$USER -p AmbientCapabilities=CAP_DAC_READ_SEARCH \
  resticprofile -c /opt/stacks/scripts/profiles.yaml local.backup --force
rp local.diff <that-id> latest | grep '^M?'   # M?: the content changed and nothing else did
```

[Restore](./recover.md#1-restore-files-or-a-folder) each listed file from `<that-id>` before that snapshot expires. In an [encrypted folder](./encryption.md) a changed block fails to read instead: the backup [ends with exit 3](./backups.md#a-job-ends-with-exit-3) and names the file.

## Run a scrub now

```bash
sudo btrfs scrub start -B <mount>     # -B: wait, then print a summary
systemctl list-timers 'btrfs-scrub*'  # when the monthly one runs next
```

The next morning's check repairs what the scrub found.

## Defragment a btrfs drive

btrfs never overwrites in place, so a file changed a little at a time (a database, any file in an encrypted folder) ends up in many pieces (btrfs calls them extents). An old piece keeps all its space until no part of it is in use, so such a file can take more room than its size. Every week `btrfsmaintenance` writes each such file over 1 MB out again in one piece, on every btrfs drive in `drives`, which frees the old pieces. It skips a file the drive has no room to copy. The backup does not read a defragmented file again. `just disks` shows its last run; `sudo btrfs filesystem usage <mount>` shows the space before and after.

```bash
sudo systemctl start --no-block btrfs-defrag.service   # the weekly job, now; --no-block: return at once
journalctl -fu btrfs-defrag                            # -f: follow its log
```

## Read a drive's SMART counters

SMART is the set of health counters inside a hard drive or SSD. USB sticks and SD cards have none. Read the whole-disk entry, not `-part1` (`ls -l /dev/disk/by-id/` lists the names).

```bash
sudo smartctl -A -d sat /dev/disk/by-id/<drive>   # -A: the counters; -d sat: through a USB adapter (-a: everything)
```

| Counter | Meaning |
|---|---|
| `Reallocated_Sector_Ct` (5), `Current_Pending_Sector` (197), `Offline_Uncorrectable` (198) | Sectors the drive could not read. A small, stable count can stay. A rising count or a failed `smartctl -t long` means replace the drive |
| `UDMA_CRC_Error_Count` (199) | The cable or USB bridge, not the disk |

`Temperature_Celsius` (194) is the only temperature reading behind a USB bridge; a hard drive in a closed enclosure can run near its limit. Some bridges cut a long self-test off ("Aborted by host"); use the read-only scan below.

## Vet a used drive

Do this before a cheap, used or worn drive holds data, and never give such a drive the `backup` role or the only copy of anything. Read its [SMART counters](#read-a-drives-smart-counters), then read its whole surface with the drive unmounted. Both take hours on 2 TB.

```bash
# systemd-run: keeps going after SSH ends. -b 4096: count in 4 KiB blocks. -sv: show progress. -o: write the bad block numbers here
# read-only; never add -w, which overwrites
sudo systemd-run --unit=scan /usr/sbin/badblocks -b 4096 -sv -o /var/tmp/bad.txt /dev/disk/by-id/<drive>
journalctl -u scan -f                           # progress
sudo smartctl -t long /dev/disk/by-id/<drive>   # the drive's own test; a pass means the whole surface reads
```

A drive with bad blocks or a failed test does not hold data here.

## Limits

- Immich re-checks its original photos and videos each night and lists a mismatch under Administration, Maintenance; it sends no alert.
- A damaged file inside an encrypted folder is repaired only while the folder is unlocked. Locked, it is reported under its encrypted name and [restored by hand](#n-damaged-files-are-not-in-the-local-backup-or-changed-since-it-and-need-you).
- Some USB enclosures pass no SMART data at all.
- The weekly defragment does not free the space `btrfs-convert` left shared between files ([drives.md](./drives.md#move-an-ext4-drive-to-btrfs)).

## If it breaks

The alert "`<host>`: drive problems" repeats every morning until its cause is gone. Its text is one or more of these.

### `<mount> is <N>% full`

The drive is at least 90% full (`full_percent` at the top of `ansible/roles/base/files/disk-check.sh`). Find what fills it with `sdu <mount>` ([terminal tools](./host.md#use-the-terminal-tools)). On the backup drive, the backup's pruning frees space only as old snapshots expire ([backups.md](./backups.md)); on the root drive, look at `/var/lib/docker` (`docker system df`). On a btrfs drive, the weekly [defragment](#defragment-a-btrfs-drive) frees what rewritten files hold; run it now if the drive filled within the week.

### `A USB device disconnected since the last check`

A drive left while it was in use, and the writes in flight failed. Switching a drive off or unplugging it does this; a loose cable or a weak power supply does too. If no one did, see [a drive drops out](./drives.md#a-drive-drops-out-or-its-writes-time-out-and-it-turns-read-only). Then [check the host's drives](#check-a-hosts-drives); if a backup was running, the next one finishes its work and the monthly check confirms the repository. Before switching a drive off, [detach it](./drives.md#detach-a-drive).

### `<N> disk errors on <drives> in the kernel log since the last check`

`<drives>` are the kernel's names, which can change at a reboot; `lsblk -o NAME,MODEL,SERIAL,MOUNTPOINT` on the host shows which drive each is. When the alert names no filesystem error as well, the drive, its cable, its USB bridge or its power misbehaved and no filesystem recorded damage. Nothing needs repair. Read the [SMART counters](#read-a-drives-smart-counters) and check the [power](./drives.md#a-drive-drops-out-or-its-writes-time-out-and-it-turns-read-only). The alert stops at the first check after the errors do.

### `Repaired <N> damaged files from the backup`

Nothing to do, and nothing was lost: each file had not changed since that backup. A drive that keeps damaging files is failing, so read its SMART counters and plan to replace it.

### `<N> damaged files are not in the local backup, or changed since it, and need you`

`just disks pinas` lists them all. For each: stop the app that uses it, then [restore it by hand](./recover.md#1-restore-files-or-a-folder) from an older snapshot, take it from another copy, or delete it. The alert is the same when the backup could not be read (its drive missing, or the repository locked by a running job), and the next check tries again. The check keeps the list in `/var/lib/disk-check/damaged` and reads each file again every morning: one that reads, or is gone, drops off, and once none is left on a drive its counters are cleared.

A path under a `.<name>.gocryptfs` folder is listed when that folder was locked at the check: unlock it, and the next morning's check repairs the file. To see its readable name now, with the folder unlocked:

```bash
# the path after .<name>.gocryptfs/; the socket is the unlocked folder's path under /run/gocryptfs, plus .sock
echo '<encrypted path>' | sudo gocryptfs-xray -decrypt-paths /run/gocryptfs<unlocked folder>.sock
```

### `btrfs on <mount> has recorded errors ... and the kernel log names no damaged file, so a scrub started`

The counters rose, and no log entry since the last check names a file. The check started one scrub, which reads every block and logs each damaged file; the next check after it finishes repairs them or lists them for you. Nothing to do. When the alert says to run one instead, the scrub could not start: [run it by hand](#run-a-scrub-now).

### `btrfs on <mount> had recorded errors ...; a scrub read every block and found no damage`

The errors left nothing damaged (a write cut short when a USB drive dropped out is the usual case), so the check cleared the counters. If they come back, check the drive's [power](./drives.md#a-drive-drops-out-or-its-writes-time-out-and-it-turns-read-only) and [SMART counters](#read-a-drives-smart-counters).

### `btrfs on <mount> has recorded errors again ... since a scrub found it clean`

Something keeps failing reads or writes without damaging a file, most often a loose cable or weak power. No second scrub starts; the monthly one reads every block again. Check the drive's [power](./drives.md#a-drive-drops-out-or-its-writes-time-out-and-it-turns-read-only) and [SMART counters](#read-a-drives-smart-counters).

### `btrfs on <mount> has recorded errors ..., and a scrub found <N> it could not fix in no file the kernel log names`

The scrub found damage outside any file that it could not fix: btrfs's own metadata. No second scrub starts for it. `sudo btrfs scrub status <mount>` shows the counts; copy off anything newer than the last backup, then treat the drive as [lost](#a-drive-will-not-mount).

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

1. Stop the stacks that use the drive (`docker compose down` in their folders under `/opt/stacks`).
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

4. Start the stacks. Files they wrote to the root drive meanwhile sit under the mount point: [detach the drive](./drives.md#detach-a-drive) to see and remove them, then start its automount again.

   ```bash
   just deploy '' --limit pinas                  # starts the stacks
   sudo systemctl start mnt-<name>.automount     # after removing the stray files: mount the drive on next use again
   ```

A btrfs drive that logs `parent transid verify failed`, or will not mount, lost writes it had confirmed, usually in a power cut. Mount it read-only, copy off anything newer than the last backup (the checksums are skipped, so those copies are unverified), reformat it with its old UUID as below, then follow [replace a lost drive](./recover.md#3-replace-a-lost-drive); in its step 2 only the deploy is left, since the `drives` entry is still right.

```bash
sudo mkdir -p /mnt/rescue
sudo mount -o ro,rescue=all /dev/disk/by-uuid/<uuid> /mnt/rescue   # ro: read-only; rescue=all: skip every check that would refuse the mount
sudo umount /mnt/rescue                                            # once the copies are off it
sudo mkfs.btrfs -f -L <label> -U <uuid> /dev/sdX1                  # -f: overwrite the damaged filesystem; -U: its old UUID
```

<details>
<summary>How the scrub and the check fit together</summary>

Debian's `btrfsmaintenance` runs the scrub on the 1st of each month: a few hours per TB on a USB hard drive, so it can overlap the nightly backup. Its job ends as succeeded whatever it finds, so the daily check (`disk-check.sh`) reads the kernel log and `btrfs device stats`. It treats a block the drive cannot read like one that fails its checksum. The check restores each file with `--verify`, and clears a drive's counters once it has repaired every damaged file it knows of on it. Counters that rise with no file named start one scrub (as a separate systemd unit, so it outlives the check); the check remembers in `/var/lib/disk-check` which counters it scrubbed for, and clears them only after a newer scrub finished with nothing it could not fix.

</details>
