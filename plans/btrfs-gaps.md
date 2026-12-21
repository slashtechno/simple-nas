# btrfs gaps: repair inside encrypted folders, no in-place conversion, weekly defragment, pi4's stick

> **Status: active plan. Parts 1 to 4 are done and deployed to both hosts. pi4's rewrite ended 2026-12-18: 12 GB freed (77 to 65 GB used); Set shared 1.4 GiB and a 4.2 GiB gap between used and file sizes remain, above part 3's targets, with no snapshots holding them: read both again after the first weekly defragment (2026-12-21). Backups, retention and the full check passed on pi4 the same day. Part 5's goal was met by a real failure on 2026-12-19: four 4 KiB blocks of a movie in pi4's encrypted stacks folder failed their checksums, and the 07:30 check restored it from the backup under its readable name (the region reads clean after). Left: that reading; delete this file after it; git history keeps it.** It records one owner's decisions and steps, not conventions: the rules are in AGENTS.md and the code.

## Goal

1. A damaged file inside an encrypted folder is put back from the backup by the daily check, like any other file.
2. The docs offer one way onto btrfs: a fresh format and a copy.
3. Every btrfs drive is defragmented weekly, so rewritten files give their old space back.
4. pi4's stick stops holding about 25 GB it cannot use.

One rule fixes the order: **the weekly defragment does not exist on `main` until pi4's stick is fixed**.

| Part | What | Where | Who |
|---|---|---|---|
| 1 | Commits A and B, deploy `base` | laptop, both hosts | anyone |
| 2 | Fix pi4's stick: in place, else reformat and restore | pi4 | owner deletes files, types the passphrase, says go before `mkfs` |
| 3 | Numbers that prove part 2 | pi4 | anyone |
| 4 | Commit C (weekly defragment), deploy `storage`: pinas, then pi4 | laptop, both hosts | anyone |
| 5 | Forced repair test in a throwaway encrypted folder; clean up | pi4 | anyone |

## Decisions

Settled by the owner: btrfs stays the default data filesystem, with gocryptfs folders, restic, the monthly scrub and the daily auto-repair. No ZFS, no move to ext4, no `chattr +C`.

| Decision | Why (measured where it says so) |
|---|---|
| The daily check asks gocryptfs for the readable name (`-ctlsock` and `gocryptfs-xray -decrypt-paths`) and restores that | gocryptfs's own, documented name translation; no lookup of ours. The backup holds the readable path, so `restore_file` works on it unchanged |
| The mapping reads the path, not a new rendered setting | A path under `<parent>/.<name>.gocryptfs/` belongs to `<parent>/<name>` (`docs/encryption.md`). Rendering `encrypted_pairs` into the script would add an array setting, a loop and empty-array handling for bash 3.2 (the tests run on macOS), for the same result |
| The socket folder is one value, `encryption_ctlsock_dir: /run/gocryptfs`, in `roles/encryption/vars/main.yml` | `unlock.sh` and `disk-check.sh` must agree on it. `site.yml` imports every role statically, so the whole play sees a role's values: base's `disk-check.sh.j2` reads it as it reads storage's `drives`, and as backup reads `encrypted_pairs` |
| Locked folder, or no name from gocryptfs: the by-hand alert, unchanged | A locked folder cannot be written. gocryptfs's own `gocryptfs.diriv` has no readable twin. `gocryptfs.conf` is in the backup under its own path and is restored from there as before |
| `btrfs-convert` leaves the docs | Measured on pi4: 109 GiB used against about 84 GB referenced, about 20 GiB "Set shared" in extents of the conversion's generation, 4.1 GB free. The conversion packs neighbouring files into shared extents; one stays whole until every file in it is rewritten |
| Weekly defragment on every btrfs drive, reinstating b7b245c2 | Measured on a fresh btrfs: the space rewritten files pinned came back in full after a defragment. pinas's `/mnt/fast` was formatted fresh (0 shared, 364 of 466 GiB) |
| Commit C lands only after part 3 passes | Measured on pi4's converted stick: a plain per-file defragment cost space. With the commit absent from `main`, no `just deploy` to pi4 can enable the job, so no guard, per-host setting or reminder is needed. Commit B removes the only documented way to make another converted drive |
| pi4: in place first, reformat second | In place needs no restore. Each file is rewritten with `btrfs filesystem defragment -czstd -f`. Tested on a throwaway btrfs: a 64 MiB file reflinked to a second one stayed fully shared after `defragment -t 32M -f` and was fully exclusive after `-czstd -f` (when compressing, the kernel skips its size and mergeable-neighbour checks, `fs/btrfs/defrag.c`). A reflink is not a conversion extent, so the smallest folder is still the trial |
| The fallback keeps the old keys and passphrase | Tested on pi4: an old `gocryptfs.conf` copied into a freshly `-init`ed folder (throwaway passphrase, wanted only for its `gocryptfs.diriv`) mounts with the old passphrase, reads and writes. The saved master keys stay valid |
| The fallback keeps the whole-disk layout (`/dev/sda`, no partition) and the old UUID | Nothing in `drives` or fstab changes |

## Part 1. Repo: commits A and B

Before the first commit, note the sizes: `wc -w docs/drives.md docs/drive-health.md` (2683 and 2001 on 2026-12-13).

### Commit A. Disk check: a damaged file in an unlocked encrypted folder is restored under its real name

gocryptfs translates names itself: mounted with `-ctlsock <socket>`, it answers `gocryptfs-xray -decrypt-paths <socket>`, which reads encrypted paths (relative to the encrypted folder) on stdin and prints the readable ones. Tested on pi4 (gocryptfs 2.5.1). A locked folder has no socket. After a killed gocryptfs the socket file stays: `gocryptfs-xray` then fails to connect, the file is reported for the owner, and the next mount replaces the orphan.

`ansible/roles/encryption/vars/main.yml` gains `encryption_ctlsock_dir: /run/gocryptfs`, with its comment. `ansible/roles/encryption/templates/unlock.sh.j2`: the folder is made once, before the folders are unlocked, and each mount gets a socket in it, named after the folder's path:

```bash
install -d -m 700 {{ encryption_ctlsock_dir | quote }}   # -d: a folder; -m 700: root only, as the socket gives out file names
```

```bash
sock={{ encryption_ctlsock_dir | quote }}"$mount.sock"   # /mnt/apps/files -> /run/gocryptfs/mnt/apps/files.sock
mkdir -p "$(dirname "$sock")"
gocryptfs -allow_other -ctlsock "$sock" "$cipher" "$mount" <<<"$PASS" >/dev/null   # -ctlsock: lets disk-check.sh ask for readable names
```

`ansible/roles/encryption/tasks/check.yml`: one more assert per folder, since a Unix socket path holds at most 107 bytes and a longer one would fail the mount at unlock:

```yaml
that: (encryption_ctlsock_dir ~ item.mount ~ '.sock').encode('utf-8') | length < 108
```

`ansible/roles/base/templates/disk-check.sh.j2`: one function beside `damaged_files`, and two lines at the top of the repair loop that swap the readable path in:

```bash
# A file under <parent>/.<name>.gocryptfs/ is the encrypted form of a file in the encrypted folder <parent>/<name>
# (docs/encryption.md). While the folder is unlocked, gocryptfs names it through its control socket (unlock.sh); prints
# nothing for a locked folder or a file gocryptfs keeps for itself (gocryptfs.diriv).
plain_file() {
  local file=$1 folder sock name
  [[ $file =~ ^(.*)/\.([^/]+)\.gocryptfs/(.*)$ ]] || return 0
  folder="${BASH_REMATCH[1]}/${BASH_REMATCH[2]}"
  sock="$ctlsock_dir$folder.sock"
  [ -S "$sock" ] || return 0
  name=$(printf '%s\n' "${BASH_REMATCH[3]}" | gocryptfs-xray -decrypt-paths "$sock" 2>/dev/null) || return 0
  [ -n "$name" ] && printf '%s/%s\n' "$folder" "$name"
}
```

```bash
plain=$(plain_file "$file")
file=${plain:-$file}
```

- `ctlsock_dir={{ encryption_ctlsock_dir | quote }}` joins the settings at the top of the script, so the test can point it at a temporary folder; the "four settings" in the header comment and the test become five.
- Nothing else changes. `restore_file` finds the mount with `findmnt -T`, which for a readable path is the gocryptfs mount: the restored copy reaches the drive encrypted, and its `mv` over the damaged file makes gocryptfs delete the damaged encrypted one. `--status` runs the same loop, so `just disks <host>` shows the readable name too.
- The header comment gains one clause on encrypted folders. No new setting for the owner.

`ansible/tests/test_disk_check.py`: two cases, a fake `gocryptfs-xray`, and a real Unix socket file per "unlocked" folder, under a short temporary folder (macOS allows 104 bytes). The fake works its answer out from its socket argument and stdin: one readable name per (socket, encrypted name) pair, nothing for any other. With two encrypted folders in the test, a wrong folder or file fails it.

| Case | The mistake it catches |
|---|---|
| Folder unlocked: the kernel log names `.vault.gocryptfs/<x>`; `vault/report.pdf` is restored and the alert names it | A mapping that picks the wrong folder or file, so a backup copy lands on another file, or none is restored. No render, lint or assert sees this |
| Folder locked (no socket): nothing is written, the alert lists the encrypted path as needing the owner | A restore attempted into a locked folder, or a damaged file dropped from the report |

Docs:

- `docs/drive-health.md`, `## Limits`, the encrypted-folder line becomes: "A damaged file inside an encrypted folder is repaired only while the folder is unlocked. Locked, it is reported under its encrypted name and [restored by hand](../docs/drive-health.md#n-damaged-files-are-not-in-the-local-backup-or-changed-since-it-and-need-you)."
- Under "`<N>` damaged files ... need you", the `find -inum` paragraph becomes the `gocryptfs-xray -decrypt-paths` command, opening with when it applies: a path under a `.<name>.gocryptfs` folder is listed when the folder was locked at the check; unlock, and the next morning's check repairs it.
- `docs/encryption.md`, "How it works": one clause that each unlocked folder has a control socket under `/run/gocryptfs`, which turns encrypted names into readable ones.

Check: `just check`.

### Commit B. Docs: moving to btrfs is a fresh format and a copy

`docs/drives.md`, `## Move an ext4 drive to btrfs`: the heading stays (`drive-health.md` links to it), the `btrfs-convert` procedure goes. New body, about 90 words:

- One sentence: format a drive fresh and copy the files onto it; `btrfs-convert` is not used here, because it packs neighbouring files into shared extents whose space is freed only when all of them are rewritten.
- With a second drive: [Add or replace a drive](../docs/drives.md#add-or-replace-a-drive), the new one formatted btrfs.
- On the same drive: [copy](../docs/drives.md#copy-a-folder-between-drives) everything to a drive with room (a locked encrypted folder copies as its `.gocryptfs` folder and keeps its key), [detach](../docs/drives.md#detach-a-drive), format with the old UUID (a link to the `mkfs.btrfs -U` line in [drive-health.md](../docs/drive-health.md#a-drive-will-not-mount), not a second copy), set `fstype: btrfs`, drop `reserved_percent`, `just deploy storage`, copy back. With no spare drive, the local backup is the copy: [recover.md section 3](../docs/recover.md#3-replace-a-lost-drive).

`docs/drive-health.md` needs no edit. `docs/research/data-integrity.md` is a research note and is left alone.

Check: `just check`, then `wc -w docs/drives.md docs/drive-health.md`: `drives.md` about 450 words shorter, `drive-health.md` within 40 words of before.

### Deploy A and B

A folder that is already unlocked gets its socket only at its next mount (`unlock_folder` returns early for a mounted folder), so each host is locked and unlocked once, or rebooted. The lock stops the apps that use the folders, the unlock starts them; a lock is refused while a backup runs.

```bash
just preview base,encryption --limit pinas   # the disk check is in base, unlock.sh in encryption; a preview changes nothing
just deploy base,encryption --limit pinas
just lock pinas
just unlock pinas
```

Then the same four lines for pi4. On each host, `sudo find /run/gocryptfs -type s` lists one socket per encrypted folder. Nothing here touches the stick's layout.

## Part 2. pi4's stick

On pi4 as the ansible user unless a line says laptop. `rp` is the alias from [recover.md](../docs/recover.md#before-you-start). Note every number in `scratch/` on the laptop.

### Step 1. Look, change nothing

```bash
findmnt -R /mnt/apps -o TARGET,SOURCE,FSTYPE          # -R: everything mounted on or under the stick, hand-made mounts included
findmnt -no SOURCE,UUID,LABEL /mnt/apps               # expected: /dev/sda (whole disk); note the UUID and label
sudo /opt/stacks/scripts/unlock.sh --status           # the three folders
/opt/stacks/scripts/backup-stale.py --status          # last night's backup ended well
journalctl -u backup-local -n 30 --no-pager           # no "exit 3": every file was read
sudo btrfs filesystem usage -b /mnt/apps | grep -E 'Device unallocated|Used:|Free \(estimated\)'   # -b: bytes
sudo btrfs device stats /mnt/apps                     # all 0
sudo btrfs subvolume list /mnt/apps                   # expected: nothing. An ext2_saved here is the conversion's ext4 image: the first thing to delete
docker info -f '{{.DockerRootDir}}'                   # /var/lib/docker: images are on the root drive and survive a reformat
```

### Step 2. The extra gocryptfs mount under `/mnt/apps/files`

The owner made one more gocryptfs folder inside `files`, which no simple-nas script unlocks. Find where its encrypted files are and whether the backup has them:

```bash
sudo find / -xdev -name gocryptfs.conf 2> /dev/null                                # root drive (-xdev: this filesystem only)
sudo find /mnt/apps /mnt/backup -name gocryptfs.conf 2> /dev/null                  # the stick, the unlocked folders and the backup drive
rp local.find gocryptfs.conf                                                       # the conf files the backup holds: the three, plus this one if its folder is backed up
rp local.ls latest <its encrypted folder> | head                                   # its encrypted files are in the newest snapshot
```

| Its encrypted folder is | In place (steps 4 to 6) | Fallback (steps 7 to 13) |
|---|---|---|
| Inside an unlocked folder, or elsewhere on the stick outside the three `.gocryptfs` folders | Rewritten with the folder that holds it; no unlock needed | Restored as it is (the backup holds its encrypted files, conf included); the owner unlocks it by hand after |
| Not in the newest snapshot | Same | **Stop before step 10**: copy it off the stick first, or it is lost |
| On the root or backup drive | Not touched | Not touched |

Mounted or locked, the backup stores its encrypted files, and those restore. `encrypted_folders` cannot adopt it where it is: the deploy refuses a listed folder inside another.

### Step 3. Owner: free space

The owner chooses and deletes; nobody else deletes anything. The archive the owner named in `files` is never deleted.

Needed: "Free (estimated)" of at least **the largest file on the stick plus 6 GiB** (4.1 GB free on 2026-12-13).

- The largest file: a file's new copy is written whole before its old pieces are freed.
- 2 GiB: the helper's stop line (step 4).
- 4 GiB: a conversion extent is freed only when every file sharing it is rewritten, so old space is held meanwhile. An allowance, not a measurement: if it is too small the helper stops, nothing is lost, and more is freed.

```bash
sudo find /mnt/apps -xdev -type f -size +1G -exec ls -lS {} +              # the largest files, biggest first
sudo gdu /mnt/apps/files                                                   # browse by size, delete with d
sudo btrfs filesystem sync /mnt/apps                                       # commit, so the freed space is counted
sudo btrfs filesystem usage -b /mnt/apps | grep 'Free (estimated)'
```

A deleted file that lived in a conversion extent frees less than its size. If the figure cannot be reached, go to step 7.

### Step 4. Stop writers and install the helper

```bash
sudo systemctl stop backup-local.timer backup-check.timer   # a locked folder fails the 02:00 backup; a deploy of the backup role starts them again
sudo /opt/stacks/scripts/unlock.sh --lock                   # stops the containers that use the folders, then unmounts them
sudo /opt/stacks/scripts/unlock.sh --status                 # all three LOCKED
```

Caddy, Tinyauth and ntfy keep running from `/mnt/apps/plain`: alerts still arrive.

```bash
sudo tee /root/defrag-folder.sh > /dev/null <<'EOF'
#!/bin/bash
# defrag-folder.sh <folder>: rewrite each file under <folder>, one at a time. Stops when the stick has under 2 GiB free.
set -uo pipefail
find "$1" -xdev -type f -print0 | while IFS= read -r -d '' file; do
  free=$(btrfs filesystem usage -b /mnt/apps | awk '/Free \(estimated\)/ {print $3}')
  if [ "$free" -lt $((2 * 1024 * 1024 * 1024)) ]; then echo "STOP: under 2 GiB free before $file"; exit 1; fi
  # -czstd: compress, which makes the kernel rewrite every piece, shared ones too; -f: write the file out before the next
  btrfs filesystem defragment -czstd -f -- "$file" || echo "FAILED: $file"
  btrfs filesystem sync /mnt/apps   # commit, so the old pieces are freed and the next reading of free space is true
done
EOF
sudo chmod 700 /root/defrag-folder.sh
```

Encrypted files do not compress, so they land uncompressed; files in `plain` end up zstd-compressed, which reads undo unseen.

The folders, smallest first (expected: `.stacks.gocryptfs`, `.appdata.gocryptfs`, `plain`, `.files.gocryptfs`):

```bash
sudo du -xs --block-size=1M /mnt/apps/* /mnt/apps/.[!.]* | sort -n   # -x: this filesystem; -s: one line each
```

### Step 5. One folder at a time

For each folder, in that order:

```bash
sudo btrfs filesystem du -s --raw <folder>                                 # before: note "Set shared" (--raw: bytes)
sudo btrfs filesystem usage -b /mnt/apps | grep -E 'Used:|Free \(estimated\)'
sudo systemd-run --unit=defrag --collect /root/defrag-folder.sh <folder>   # a transient unit: it goes on if SSH drops; --collect: forget it after
journalctl -fu defrag                                                      # follow; Ctrl-C leaves it running
systemctl is-active defrag                                                 # "inactive" when it has ended
sudo btrfs filesystem du -s --raw <folder>                                 # after
sudo btrfs filesystem usage -b /mnt/apps | grep -E 'Used:|Free \(estimated\)'
```

It commits after every file, so many small files take long; about 84 GB is rewritten in all, with the encrypted apps down. "Set shared" says whether the rewrite worked. Free space dips during a folder and comes back as the last file of each conversion extent is rewritten, so it is judged in step 6.

| After a folder | Do |
|---|---|
| "Set shared" fell to near 0 | Next folder |
| "Set shared" barely moved (first folder: this is the trial) | Stop. Step 7 |
| The log says `STOP: under 2 GiB free` | The owner frees more and the folder is run again (files already done are rewritten again: slow, harmless), or step 7 |
| `FAILED:` lines | Read the error; a file that cannot be read is a damaged file, for the daily check |

To stop it: `sudo systemctl stop defrag`. A rewrite changes no file's content, so there is nothing to undo.

### Step 6. In-place result

```bash
sudo btrfs filesystem du -s --raw /mnt/apps        # folders still locked, so it reads only the stick
sudo btrfs filesystem usage -b /mnt/apps
```

Passed when "Set shared" is under 0.5 GiB and Data "Used" is within 2 GiB of "Exclusive" plus "Set shared". Then:

```bash
sudo btrfs balance start -dusage=25 /mnt/apps      # only if "Device unallocated" is under 2 GiB: repacks data chunks under a quarter full, so metadata has room to grow
sudo rm /root/defrag-folder.sh
```

Laptop: `just unlock pi4`, then `just deploy backup --limit pi4` (starts the timers). Go to part 3. Not passed: step 7.

### Fallback: fresh btrfs, restore from the local backup

Steps 7 to 9 change nothing on the stick. **Step 10 is the point of no return**: from there the undo is the backup, so it is read in full and copied first.

What the backup does not hold, so a reformat loses it:

- Files changed after the last backup (step 9 takes one with the writers stopped).
- What the exclude list names (`grep -v '^#' /opt/stacks/scripts/restic-excludes-local.txt`): by default caches, which rebuild.
- The encrypted files themselves. The backup holds the decrypted files and each `gocryptfs.conf`; the restore encrypts them again under the same keys (step 11).
- Any file the backup could not read (an "exit 3" run names them).
- The extra gocryptfs folder, if step 2 found it outside the snapshot.

### Step 7. Unlock and back up

Laptop: `just unlock pi4`. Then on pi4:

```bash
sudo systemctl start backup-local                 # returns when it ends
journalctl -u backup-local -n 30 --no-pager       # no error, no "exit 3"
ls -A /mnt/apps; rp local.ls latest /mnt/apps     # every top-level name on the stick is in the snapshot, or is one you can lose
```

### Step 8. Read the whole repository, then copy it

```bash
sudo systemctl start backup-check                 # restic check --read-data: every stored byte against its checksum; hours
journalctl -u backup-check -n 20 --no-pager       # "no errors were found"
```

The second copy goes on another drive, not `/mnt/backup`; the owner names it. With `<copy>` a folder on a drive plugged into pi4:

```bash
sudo rsync -a --info=progress2 /mnt/backup/restic-repo/ <copy>/restic-repo/          # -a: keep owners, modes, times; trailing /: the contents
sudo rsync -a --checksum --dry-run --itemize-changes /mnt/backup/restic-repo/ <copy>/restic-repo/   # reads both sides and compares; must print nothing
cp ~/.restic-password <a place off pi4>           # only if the password manager does not already have it
```

### Step 9. Stop the writers, last backup, record what to compare

```bash
sudo /opt/stacks/scripts/unlock.sh --status                  # lists nothing locked; stop the apps that write first: the owner's stacks in Dockge, then `docker stop copyparty`
sudo systemctl start backup-local                            # minutes: only what changed since step 7
# Structure only, minutes. restic itself, not `rp local.check`: the profile sets read-data, which reads everything again.
# -r, -p: the repository and password file, as /opt/stacks/scripts/profiles.yaml names them
restic -r /mnt/backup/restic-repo -p ~/.restic-password check
sudo rsync -a /mnt/backup/restic-repo/ <copy>/restic-repo/   # bring the copy up to the same snapshot
rp local.snapshots --latest 1                                # note the ID: step 12 restores it
for folder in appdata stacks files plain; do sudo du -s --apparent-size --block-size=1M /mnt/apps/$folder; sudo find /mnt/apps/$folder -xdev | wc -l; done   # sizes and file counts, to compare after
for name in appdata stacks files; do sudo cp /mnt/apps/.$name.gocryptfs/gocryptfs.conf /root/$name.gocryptfs.conf; done   # each folder's key file, onto the root drive; the snapshot holds them too
sudo ls -l /root/*.gocryptfs.conf                            # three files, none empty
```

### Step 10. Reformat (owner says go)

```bash
sudo systemctl stop backup-local.timer backup-check.timer disk-check.timer
docker stop $(docker ps -q)                                  # before the lock, so the lock records nothing to start again. Caddy, Tinyauth and ntfy too: no alerts until step 13
sudo /opt/stacks/scripts/unlock.sh --lock
sudo test ! -s /opt/stacks/scripts/.stopped-for-lock && echo "nothing to start"   # no output: delete that file, or step 11's unlock starts its apps on empty folders
sudo fuser -vm /mnt/apps                                     # must list nothing
sudo systemctl stop mnt-apps.automount mnt-apps.mount
lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE,UUID /dev/sda         # the stick, by size, model and the UUID from step 1; not the backup drive
sudo mkfs.btrfs -f -L <label> -U <uuid> /dev/sda             # -f: overwrite; -L, -U: the label and UUID from step 1
sudo systemctl start mnt-apps.automount
findmnt -no FSTYPE,UUID /mnt/apps/.                          # btrfs and the old UUID
```

Laptop: `just deploy storage --limit pi4` (creates `appdata`, sets the owner).

### Step 11. Encrypted folders, with their old keys

```bash
for name in appdata stacks files; do
  sudo mkdir -p /mnt/apps/$name /mnt/apps/.$name.gocryptfs
  sudo gocryptfs -init -q -extpass 'echo throwaway' /mnt/apps/.$name.gocryptfs   # wanted only for a fresh gocryptfs.diriv; -extpass: take the passphrase from this command
  sudo cp /root/$name.gocryptfs.conf /mnt/apps/.$name.gocryptfs/gocryptfs.conf   # the old conf over the throwaway one: the old master key and the usual passphrase
done
```

Laptop: `just unlock pi4`, with the usual passphrase. All three show `unlocked` in `unlock.sh --status`, and `docker ps` lists nothing.

### Step 12. Restore

```bash
# systemd-run: goes on if SSH drops. --no-cache: keep root out of the backup user's cache. --include: only the stick. --target /: back in place. --verify: read each file back
sudo systemd-run --unit=restore --collect resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include /mnt/apps --target / --verify
journalctl -fu restore                                       # hours; ends with a summary and no errors
```

The restore writes each `gocryptfs.conf` again; it is the same file. Checkpoint, before anything starts:

```bash
sudo /opt/stacks/scripts/unlock.sh --lock
sudo /opt/stacks/scripts/unlock.sh                           # asks for the passphrase
sudo ls /mnt/apps/appdata /mnt/apps/files | head             # real names
# the du and find loop from step 9 again: the same sizes and counts, less what the exclude list names
```

A mismatch stops here: both copies of the backup are intact.

### Step 13. Start everything

Laptop:

```bash
just deploy '' --limit pi4 -e docker_recreate=always         # every role and stack; recreate unchanged containers too; starts the timers
```

Then the owner starts the Dockge stacks in Dockge and unlocks the extra gocryptfs folder by hand. On pi4:

```bash
sudo btrfs scrub start -B /mnt/apps                          # -B: wait; reads every block; must report no errors
sudo systemctl start backup-local                            # reads every file again (new inode numbers), stores little
sudo rm /root/*.gocryptfs.conf
```

Keep `<copy>` until part 3 passes and a week of backups has run, then delete it.

## Part 3. Numbers that prove it (pi4)

```bash
sudo /opt/stacks/scripts/unlock.sh --lock                    # du reads only the stick while locked; skip the lock and run du per .gocryptfs folder and plain instead
sudo btrfs filesystem du -s /mnt/apps
sudo btrfs filesystem usage /mnt/apps
sudo btrfs device stats /mnt/apps
```

Laptop, after: `just unlock pi4`.

| Number | Before | Passed |
|---|---|---|
| `du -s` "Set shared" | about 20 GiB | under 0.5 GiB |
| `usage` Data "Used", less the sum of `du -s` "Exclusive" and "Set shared" | about 25 GiB | under 2 GiB |
| `usage` "Free (estimated)" | 4.1 GB | about 116 GiB less what the files reference |
| `usage` "Device unallocated" | | 2 GiB or more |
| Metadata and System profile | | DUP |
| `device stats`, scrub | | all 0, no errors |
| `just backups pi4`, `just disks pi4` | | a backup since the fix; no damaged files |

## Part 4. Commit C and its deploys (only after part 3 passes)

### Commit C. Storage: btrfsmaintenance defragments every btrfs drive weekly

`git revert d74a6e6b` brings b7b245c2 back whole (the storage role's `BTRFS_DEFRAG_PATHS` and `BTRFS_DEFRAG_PERIOD`, and three places in `docs/drive-health.md`). Read the diff against it, then `just check`. No new test: nothing here is a backup, encryption, lockout or secrets risk, and "Deploy C" reads the result on each host.

The job walks each path with `find -xdev`, so it works on the `.gocryptfs` files and never enters a gocryptfs mount. Confirm on a host: `grep -n find /usr/share/btrfsmaintenance/btrfs-defrag.sh`.

### Deploy C

pinas first: its drive is the measured good case.

```bash
just preview storage --limit pinas
just deploy storage --limit pinas
```

On pinas:

```bash
grep -E '^BTRFS_(SCRUB_MOUNTPOINTS|DEFRAG_PATHS|DEFRAG_PERIOD)=' /etc/default/btrfsmaintenance
systemctl list-timers 'btrfs-defrag*' 'btrfs-scrub*' --no-pager      # both scheduled
sudo btrfs filesystem usage -b /mnt/fast | grep 'Free (estimated)'     # note it
sudo systemctl start --no-block btrfs-defrag.service                 # the weekly job, once, now
journalctl -fu btrfs-defrag
sudo btrfs filesystem usage -b /mnt/fast | grep 'Free (estimated)'     # the same or more
```

Then pi4, the same with `/mnt/apps`. Stop on either host if free space is lower after the run. Undo: on that host, set `BTRFS_DEFRAG_PATHS=""` and `BTRFS_DEFRAG_PERIOD="none"` in `/etc/default/btrfsmaintenance` and `sudo systemctl restart btrfsmaintenance-refresh.service`; then revert commit C.

## Part 5. Forced repair test in an encrypted folder (pi4), then clean up

A real checksum failure, on a throwaway btrfs in a file on the backup drive; the stick is never written raw. It is mounted under `/mnt/apps/plain`, so the nightly backup covers it, and holds a throwaway gocryptfs folder whose socket is named by `unlock.sh`'s rule. Do it in one sitting, well clear of 02:00 and 07:30.

```bash
T=/mnt/apps/plain/disk-check-test
S=/run/gocryptfs$T/vault.sock                                  # where disk-check.sh looks for this folder's socket
sudo install -d -m 700 /run/gocryptfs && sudo mkdir -p /run/gocryptfs$T   # as unlock.sh makes them
truncate -s 2G /mnt/backup/disk-check-test.img                 # a sparse 2 GiB file: big enough that data is stored once (no second copy to self-heal from)
sudo mkfs.btrfs -q /mnt/backup/disk-check-test.img
sudo mkdir $T && sudo mount -o loop /mnt/backup/disk-check-test.img $T
sudo mkdir $T/.vault.gocryptfs $T/vault
sudo gocryptfs -init -q -extpass 'echo throwaway' $T/.vault.gocryptfs          # -extpass: take the passphrase from this command
sudo gocryptfs -allow_other -ctlsock $S -extpass 'echo throwaway' $T/.vault.gocryptfs $T/vault
sudo dd if=/dev/urandom of=$T/vault/throwaway.bin bs=1M count=1                # 1 MiB of noise
sudo sha256sum $T/vault/throwaway.bin | tee /var/tmp/throwaway.sha256
sudo systemctl start backup-local                                              # the newest snapshot holds it
rp local.ls latest $T/vault                                                    # lists throwaway.bin
```

Damage one block of the encrypted file, with the scratch filesystem unmounted so no cache hides it:

```bash
E=$(sudo find $T/.vault.gocryptfs -type f ! -name 'gocryptfs.*')               # the one encrypted file
sudo dd if="$E" of=/var/tmp/throwaway.block bs=4096 skip=1 count=1             # its second 4 KiB block
sudo umount $T/vault && sudo umount $T
sudo python3 - <<'EOF'
import mmap, os
block = open("/var/tmp/throwaway.block", "rb").read()
with open("/mnt/backup/disk-check-test.img", "r+b") as image:
    data = mmap.mmap(image.fileno(), 0)
    at = data.find(block)
    assert at >= 0 and data.find(block, at + 1) < 0, "the block must be in the image exactly once"
    data[at:at + 4096] = os.urandom(4096)   # only ever this image file
    data.flush()
EOF
sudo mount -o loop /mnt/backup/disk-check-test.img $T
sudo gocryptfs -allow_other -ctlsock $S -extpass 'echo throwaway' $T/.vault.gocryptfs $T/vault
sudo cat $T/vault/throwaway.bin > /dev/null                                    # expected: Input/output error
sudo dmesg | grep 'csum failed' | tail -n 2                                    # the kernel names the loop device and an inode
```

| Run | Expected |
|---|---|
| `sudo /opt/stacks/scripts/disk-check.sh --status` | "Damaged files:" lists `$T/vault/throwaway.bin`, the real name; the scratch mount shows `corruption_errs` |
| `sudo umount $T/vault`, then `--status` again | lists the path under `$T/.vault.gocryptfs/`; then mount the vault again (the same `gocryptfs` line) |
| `sudo /opt/stacks/scripts/disk-check.sh` | exits 1 and sends one alert: "Repaired 1 damaged files from the backup: `$T/vault/throwaway.bin`" |
| `sudo sha256sum -c /var/tmp/throwaway.sha256` | OK |
| `sudo btrfs device stats $T`; `ls -A $T/vault` | all 0; no `.disk-check-restore` |

Clean up:

```bash
sudo umount $T/vault && sudo umount $T && sudo rmdir $T /run/gocryptfs$T /run/gocryptfs/mnt/apps/plain
rm /mnt/backup/disk-check-test.img; sudo rm /var/tmp/throwaway.block /var/tmp/throwaway.sha256
```

A row that fails is a bug in commit A: fix it there, with a test case.

Then: delete this file and its `TODO.md` line, and delete `<copy>` when its week is up.

## Not done

- The extra gocryptfs folder stays the owner's, outside `encrypted_folders`.
- No balance on a schedule.
- No edit to `recover.md` section 3, which sets folders up with new keys. It could take step 11's route (the old `gocryptfs.conf` from the snapshot, so the keys stay): a follow-up.
