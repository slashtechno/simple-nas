# Mounts named by role

> **Status: active plan. Delete this file when both hosts are done; git history keeps it.** It records one owner's steps, not conventions: the rules are in AGENTS.md and the code.

Both hosts mount each drive at the name of its role, as [drives.md](../docs/drives.md) does: `/mnt/fast`, `/mnt/primary`, `/mnt/backup`. A drive that holds `fast` and `primary` is `/mnt/fast`, since `primary` is the role a bulk drive takes over later. Copyparty's files are in the default `<primary>/shared/files` on both. A rename moves no data: the folders stay on the same filesystem.

What stays different, and why: pi4 encrypts `appdata`, `stacks` and `shared`, so Caddy, Tinyauth and ntfy keep their data in `plain` (the unlock page needs them while locked), and its restic cache stays on the backup drive (its fast drive is slow to write).

- [x] pinas: `/mnt/t7` → `/mnt/fast`.
- [x] pi4: `/mnt/apps` → `/mnt/fast`, and `files` → `shared/files`.

## Steps, per host

1. Check that last night's backup succeeded (`systemctl show backup-local -p Result`), and note each top folder's file count and size:

   ```bash
   for d in /mnt/<old>/*/; do echo "$d $(sudo find "$d" -xdev | wc -l) $(sudo du -s --apparent-size --block-size=1M "$d" | cut -f1)"; done
   ```

2. Find the paths Ansible does not write: stacks made in Dockge and hand edits.

   ```bash
   sudo grep -rlE '/mnt/<old>' /etc/fstab /etc/systemd/system <dockge_stacks_dir>/*/   # each hit outside fstab is edited by hand
   ```

3. Note which containers run (`docker ps`), so step 8 starts only those. Stop everything that uses the drive: `docker compose down` in each `/opt/stacks/<stack>` and each running Dockge stack (one started from several compose files needs each `-f`), then `sudo fuser -vm /mnt/<old>` must list nothing. Unmount any bind mount inside it (`findmnt -R /mnt/<old>`). On pi4, lock (`sudo /opt/stacks/scripts/unlock.sh --lock`).
4. pi4 only, while locked: `sudo mv /mnt/apps/.files.gocryptfs /mnt/apps/.shared.gocryptfs`, then `sudo chattr -i /mnt/apps/files && sudo rmdir /mnt/apps/files`. The ciphertext does not depend on its path.
5. Detach: `sudo systemctl stop mnt-<old>.automount mnt-<old>.mount`; `findmnt /mnt/<old>` prints nothing.
6. In the host's `vars.yml`, change the drive's `mount` (and, on pi4, `encrypted_folders`, the `plain` data dirs and the `files` folder's `dir`). Deploy `storage` only, take the old line out of `/etc/fstab` by hand (the role never removes one), then:

   ```bash
   sudo systemctl daemon-reload            # forget the old mount units
   sudo rmdir /mnt/<old>                   # the empty mount point on the root drive
   sudo systemctl start mnt-fast.mount     # mounts the drive at its new name
   ```

7. pi4: `just deploy encryption,backup --limit pi4`, unlock, then move the old files into place inside the unlocked folder: `sudo mkdir /mnt/fast/shared/files && sudo find /mnt/fast/shared -mindepth 1 -maxdepth 1 ! -name files -exec mv -t /mnt/fast/shared/files {} +`.
8. Deploy everything: `just deploy '' --limit <host>`. Then start the Dockge stacks that ran before.
9. Check: the counts and sizes of step 1 match, the apps open, the unlock page works (pi4). Run one backup under `systemd-run` so a dropped SSH does not stop it; it reads every file once, since the paths are new:

   ```bash
   sudo systemd-run --unit=backup-local-now --collect systemctl start backup-local   # --collect: no unit left behind
   ```

   Snapshots of the old paths stay readable, and `forget` keeps them as their own group: forget it by hand once the new group has a week of snapshots (`rp local.snapshots`).
