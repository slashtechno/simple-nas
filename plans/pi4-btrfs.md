# pi4's data stick from ext4 to btrfs, in place

> **Status: steps 1-4 and the scrub done (2026-12-10); step 10 running (2026-12-11) before the unlock, since the conversion left metadata no room. The plain balance failed with ENOSPC, so it runs with a 4 GB loop device on the root drive lent to the filesystem (`/var/tmp/btrfs-spare.img`, devid 2), removed after. Delete this file when step 9 is done; git history keeps it.** It records one owner's steps, not conventions: the rules are in AGENTS.md and the code.

`/dev/sda` (`/mnt/apps`, 115 GB, 80% full) becomes btrfs with `btrfs-convert`, which needs no second drive: it writes btrfs's metadata into the free space, leaves the file data where it is, computes a checksum for every block, and keeps the ext4 filesystem as `ext2_saved/image` so `btrfs-convert -r` can undo it until that image is deleted ([btrfs-convert](https://btrfs.readthedocs.io/en/latest/btrfs-convert.html), btrfs-progs 6.14). Upstream prefers a fresh mkfs and a copy where a second drive is at hand; the local backup is the fallback here. Page size and ext4 block size are both 4096, as the conversion requires.

1. Read the whole local backup (`sudo systemctl start backup-check`); it must pass.
2. Stop the timers and everything on the stick:

   ```bash
   sudo systemctl stop backup-local.timer backup-check.timer disk-check.timer
   sudo umount <the hand-made bind mount>                # one the owner made by hand
   sudo /opt/stacks/scripts/unlock.sh --lock             # stops the containers using the folders, unmounts them
   docker stop $(docker ps -q)                           # Caddy, Tinyauth and ntfy use /mnt/apps/plain
   sudo fuser -vm /mnt/apps                              # must list nothing
   sudo systemctl stop mnt-apps.automount mnt-apps.mount
   ```

3. Check, then convert (in a transient unit, so a dropped SSH session does not stop it):

   ```bash
   sudo e2fsck -f -p /dev/sda                            # -f: check even if clean; -p: safe fixes only, stop otherwise
   sudo systemd-run --unit=btrfs-convert --wait --collect btrfs-convert --uuid copy --copy-label /dev/sda
   journalctl -u btrfs-convert                           # the conversion's output
   ```

4. In `config/host_vars/pi4/vars.yml`, the `/mnt/apps` drive gets `fstype: btrfs` and loses `reserved_percent`. Deploy storage, which rewrites the fstab line and mounts it: `just deploy storage --limit pi4`.
5. Unlock (the passphrase is the owner's): `just unlock pi4`.
6. The bind mount again: the owner's hand-made bind mount.
7. Everything else: `just deploy '' --limit pi4` (starts the stacks and the timers, installs the monthly scrub).
8. Read every block once: `sudo btrfs scrub start -B /mnt/apps`; it must report no errors.
9. A backup: `sudo systemctl start backup-local`. The two files the stick damaged before the conversion still fail to read (gocryptfs), as before.

Undo, any time before step 10: stop as in step 2, `sudo umount /mnt/apps`, `sudo btrfs-convert -r /dev/sda`, put `fstype: ext4` and `reserved_percent` back, `just deploy storage --limit pi4`.

10. Right after a clean scrub (`sudo btrfs scrub start -B /mnt/apps`), before the apps write: the conversion fills the whole device with data chunks, leaving metadata no room to grow. End the undo, free whole chunks, and keep two copies of metadata, as a fresh btrfs does:

    ```bash
    sudo btrfs subvolume delete /mnt/apps/ext2_saved     # frees the ext4 image; no undo after this
    sudo btrfs balance start -dusage=50 /mnt/apps        # packs half-empty data chunks together, freeing the rest
    sudo btrfs balance start -mconvert=dup /mnt/apps     # metadata twice on the drive, so a scrub repairs it
    sudo btrfs filesystem usage /mnt/apps                # "Device unallocated" must be a few GiB
    ```
