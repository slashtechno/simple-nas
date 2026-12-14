# btrfs gaps: repair inside encrypted folders, no in-place conversion, weekly defragment, pi4's stick

> **Status: active plan, nothing started. Waits for: the owner freeing about 20 GB on pi4's stick (part 2, step 3) and naming where the second copy of pi4's backup goes (part 2, step 8). Delete this file when part 5 is done; git history keeps it.** It records one owner's decisions and steps, not conventions: the rules are in AGENTS.md and the code.

## Goal

1. A damaged file inside an encrypted folder is put back from the backup by the daily check, like any other file.
2. The docs offer one way onto btrfs: a fresh format and a copy.
3. Every btrfs drive is defragmented weekly, so rewritten files give their old space back.
4. pi4's stick stops holding about 25 GB it cannot use.

The order is fixed by one rule: **the weekly defragment does not exist on `main` until pi4's stick is fixed**, so no deploy can switch it on there early.

| Part | What | Where | Who |
|---|---|---|---|
| 1 | Commits A and B, deploy `base` | laptop, both hosts | anyone |
| 2 | Fix pi4's stick: in place, else reformat and restore | pi4 | owner deletes files, types passphrases, says go before `mkfs` |
| 3 | Numbers that prove part 2 | pi4 | anyone |
| 4 | Commit C (weekly defragment), deploy `storage`: pinas, then pi4 | laptop, both hosts | anyone |
| 5 | Forced repair test in a throwaway encrypted folder; clean up | pi4 | anyone |

## Decisions

Settled by the owner; not re-opened here: btrfs stays the default data filesystem, with gocryptfs folders, restic, the monthly scrub and the daily auto-repair. No ZFS, no move to ext4, no `chattr +C`.

| Decision | Why (measured where it says so) |
|---|---|
| The daily check asks gocryptfs for the readable name (`-ctlsock` and `gocryptfs-xray -decrypt-paths`) and restores that | gocryptfs's own, documented name translation, tested on pi4; no lookup of ours. The backup holds the readable path, so `restore_file` works on it unchanged |
| The mapping reads the path, not a new rendered setting | A path under `<parent>/.<name>.gocryptfs/` belongs to `<parent>/<name>`: the rule `encrypted_pairs` implements and `docs/encryption.md` states. Rendering the pairs into the script would add a fifth setting, a bash loop over two arrays and empty-array handling for bash 3.2 (the tests run on macOS), for the same result |
| Locked folder (no socket), or no name: today's by-hand alert | A locked folder cannot be written. gocryptfs's own files (`gocryptfs.diriv`) have no decrypted twin. `gocryptfs.conf` is in the backup under its own path and keeps being restored from there |
| `btrfs-convert` leaves the docs | Measured on pi4: `df` 109 GiB used against about 84 GB referenced, about 20 GiB "Set shared" in extents of generation 29 (the conversion) against a current generation of 4375, 4.1 GB free. The conversion packs neighbouring files into shared extents; one stays whole until every file in it is rewritten |
| Weekly defragment on every btrfs drive, reinstating b7b245c2 | Measured on a fresh btrfs: the space rewritten files pinned came back in full after a defragment. pinas's `/mnt/t7` was formatted fresh (0 shared, 364 of 466 GiB) |
| Commit C lands only after part 3 passes | Measured on pi4's converted stick: per-file defragment cost space. With the commit absent from `main`, a routine `just deploy` to pi4 cannot enable the job; no guard, per-host setting or reminder is needed. Commit B removes the only documented way to make another converted drive |
| pi4: in place first, reformat second | In place keeps the keys and needs no restore. It may not work: see the note below. The first, smallest folder is the trial |
| Fallback follows `recover.md` section 3 as written (new master keys) | It is the documented, already-tested way. The restore writes through freshly set-up folders; the old `gocryptfs.conf` files are set aside |
| The fallback keeps the whole-disk layout (`/dev/sda`, no partition) and the old UUID | Nothing in `drives` or fstab changes |

**Why the in-place route may stop early.** The kernel's defragment merges neighbouring pieces of a file; a file that is already one piece is skipped (`fs/btrfs/defrag.c`, `defrag_collect_targets`: an extent with no mergeable neighbour is not a target). A conversion extent shared by such files stays pinned however often it runs. Read from the source, not tested here: step 5's first folder shows it within minutes.

## Part 1. Repo: commits A and B

Before the first commit, note the sizes: `wc -w docs/drives.md docs/drive-health.md` (2683 and 2001 on 2026-12-13).

### Commit A. Disk check: a damaged file in an unlocked encrypted folder is restored under its real name

gocryptfs translates names itself: mounted with `-ctlsock <socket>`, it answers `gocryptfs-xray -decrypt-paths <socket>`, which reads encrypted paths (relative to the encrypted folder) on stdin and prints the readable ones. Tested on pi4 (gocryptfs 2.5.1): `0_KdJf5d9UymKOvuJaOqEg/y7pJfmeaA4zLy751DnGkjA` printed `Photos 2026/beach.jpg`. The socket exists only while the folder is mounted, so "no socket" means "locked".

`ansible/roles/encryption/templates/unlock.sh.j2`: each mount gets a socket under `/run/gocryptfs`, named after the folder's path:

```bash
sock="/run/gocryptfs$mount.sock"                         # /mnt/apps/files -> /run/gocryptfs/mnt/apps/files.sock
mkdir -p "$(dirname "$sock")"
gocryptfs -allow_other -ctlsock "$sock" "$cipher" "$mount" <<<"$PASS" >/dev/null   # -ctlsock: lets disk-check.sh ask for readable names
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

- `ctlsock_dir=/run/gocryptfs` joins the settings at the top of the script, so the test can point it at a temporary folder.
- Nothing else changes. `restore_file` finds the mount with `findmnt -T`, which for a readable path is the gocryptfs mount, so the restored copy is written into `<folder>/.disk-check-restore` and reaches the drive encrypted. `mv` over the damaged file makes gocryptfs delete the damaged encrypted file. The counters are cleared by the existing `under "$mount"` test, since an encrypted folder sits on the drive it protects.
- `--status` (`just disks <host>`) shows the readable name too, as it runs the same loop.
- The header comment gains one clause on encrypted folders. No new setting for the owner.

`ansible/tests/test_disk_check.py`: two cases, one fake tool (`gocryptfs-xray`, which prints a fixed readable name), and a real Unix socket file created by the test while "unlocked".

| Case | The mistake it catches |
|---|---|
| Folder unlocked: the kernel log names `.vault.gocryptfs/<x>`; `vault/report.pdf` is restored and the alert names it | A mapping that picks the wrong folder or file, so a backup copy lands on another file, or none is restored. No render, lint or deploy assert sees this |
| Folder locked (no socket): nothing is written, the alert lists the encrypted path as needing the owner | A restore attempted into a locked folder, or a damaged file dropped from the report |

No case for `gocryptfs.diriv` (falls out of "no name"), none for wording.

Docs:

- `docs/drive-health.md`, `## Limits`, the encrypted-folder line becomes: "A damaged file inside an encrypted folder is repaired only while the folder is unlocked. Locked, it is reported under its encrypted name and [restored by hand](../docs/drive-health.md#n-damaged-files-are-not-in-the-local-backup-or-changed-since-it-and-need-you)."
- Under "`<N>` damaged files ... need you", the `find -inum` paragraph becomes the `gocryptfs-xray -decrypt-paths` command, opening with when it applies: a path under a `.<name>.gocryptfs` folder is listed when the folder was locked at the check; unlock, and the next morning's check repairs it.
- `docs/encryption.md`, "How it works": one clause that each unlocked folder has a control socket under `/run/gocryptfs`, which turns encrypted names into readable ones.

Check: `just check`. Deploy `encryption` too: the socket appears at the next unlock.

### Commit B. Docs: moving to btrfs is a fresh format and a copy

`docs/drives.md`, `## Move an ext4 drive to btrfs`: the heading stays (links from `drive-health.md` keep working), the six-step `btrfs-convert` procedure goes. New body, about 90 words:

- One sentence: format a drive fresh and copy the files onto it; `btrfs-convert` is not used here, because it packs neighbouring files into shared extents whose space cannot be freed until all of them are rewritten, which needs free space the drive rarely has.
- With a second drive: [Add or replace a drive](../docs/drives.md#add-or-replace-a-drive), the new one formatted btrfs.
- On the same drive: copy everything to any drive with room ([Copy a folder between drives](../docs/drives.md#copy-a-folder-between-drives); a locked encrypted folder copies as its `.gocryptfs` folder and keeps its key), [detach](../docs/drives.md#detach-a-drive), format with the old UUID (link to the `mkfs.btrfs -U` line in [drive-health.md](../docs/drive-health.md#a-drive-will-not-mount), not a second copy of it), set `fstype: btrfs`, drop `reserved_percent`, `just deploy storage`, copy back. With no spare drive, the local backup is the copy: [recover.md section 3](../docs/recover.md#3-replace-a-lost-drive).

`docs/drive-health.md`, "Choose btrfs or ext4": the link text "move an ext4 drive" stays; no other edit. `docs/research/data-integrity.md` is a research note and is left alone.

Check: `just check` (`_links` covers the anchors), then `wc -w docs/drives.md docs/drive-health.md`. Expected: `drives.md` about 450 words shorter, `drive-health.md` within 40 words of before.

### Deploy A and B

```bash
just preview base --limit pinas   # the disk check is in the base role; a preview changes nothing
just deploy base --limit pinas
just preview base --limit pi4
just deploy base --limit pi4
```

pi4's morning check then repairs inside its three folders. Nothing here touches the stick's layout, so this is safe before part 2.

## Part 2. pi4's stick

Run on pi4 as the ansible user unless a line says laptop. `rp` is the alias from [recover.md](../docs/recover.md#before-you-start). Keep a note of every number in `scratch/` on the laptop.

### Step 1. Look, change nothing

```bash
findmnt -R /mnt/apps -o TARGET,SOURCE,FSTYPE          # -R: everything mounted on or under the stick, hand-made mounts included
findmnt -no SOURCE,UUID,LABEL /mnt/apps               # expected: /dev/sda (whole disk); note the UUID and label
sudo /opt/stacks/scripts/unlock.sh --status           # the three folders
/opt/stacks/scripts/backup-stale.py --status          # last night's backup ended well
journalctl -u backup-local -n 30 --no-pager           # no "exit 3": every file was read
sudo btrfs filesystem usage -b /mnt/apps | grep -E 'Device unallocated|Used:|Free \(estimated\)'   # -b: bytes
sudo btrfs device stats /mnt/apps                     # all 0
docker info -f '{{.DockerRootDir}}'                   # /var/lib/docker: images are on the root drive and survive a reformat
```

### Step 2. The extra gocryptfs mount under `/mnt/apps/files`

The owner made one more gocryptfs folder inside `files`. No simple-nas script unlocks it, and it is locked since the last reboot. Find where its encrypted files are and whether the backup has them:

```bash
sudo find / -xdev -name gocryptfs.conf 2> /dev/null                                # root drive (-xdev: this filesystem only)
sudo find /mnt/apps /mnt/backup -name gocryptfs.conf 2> /dev/null                  # the stick, the unlocked folders and the backup drive
rp local.find gocryptfs.conf                                                       # the conf files the backup holds: the three, plus this one if its folder is backed up
rp local.ls latest <its encrypted folder> | head                                   # its encrypted files are in the newest snapshot
```

| Its encrypted folder is | In place (steps 4 to 6) | Fallback (steps 7 to 14) |
|---|---|---|
| Inside an unlocked folder, or elsewhere on the stick outside the three `.gocryptfs` folders | Defragmented with the folder that holds it; no unlock needed | Restored as it is (the backup holds its encrypted files, conf included); the owner unlocks it by hand after |
| Not in the newest snapshot | Same | **Stop before step 11**: copy it off the stick first, or it is lost |
| On the root or backup drive | Not touched | Not touched |

While it is mounted the backup also stores its decrypted files; while locked, only the encrypted ones. Either restores. Whether to keep a second layer inside an already encrypted folder is an open question below; the deploy refuses a listed folder inside another, so `encrypted_folders` cannot adopt it where it is.

### Step 3. Owner: free about 20 GB

The owner chooses and deletes; nobody else deletes anything. The archive the owner named in `files` is never deleted.

```bash
sudo gdu /mnt/apps/files                                                   # browse by size, delete with d
sudo btrfs filesystem sync /mnt/apps                                       # commit, so the freed space is counted
sudo btrfs filesystem usage -b /mnt/apps | grep 'Free (estimated)'         # expected: about 24 GB
```

Checkpoint: free space is at least the largest file on the stick plus 2 GiB (`sudo find /mnt/apps -xdev -type f -size +4G -exec ls -l {} +`). A file larger than that cannot be defragmented; if it is the named archive, go to step 7.

A deleted file that lived in a conversion extent may free little. If 20 GB of deletions free far less, that is the same finding as a failed trial: go to step 7.

### Step 4. Stop writers and install the helper

```bash
sudo systemctl stop backup-local.timer backup-check.timer   # a locked folder fails the 02:00 backup; a deploy of the backup role starts them again
sudo /opt/stacks/scripts/unlock.sh --lock                   # stops the containers that use the folders, then unmounts them
sudo /opt/stacks/scripts/unlock.sh --status                 # all three LOCKED
```

Caddy, Tinyauth and ntfy keep running from `/mnt/apps/plain`, so alerts still arrive.

```bash
sudo tee /root/defrag-folder.sh > /dev/null <<'EOF'
#!/bin/bash
# defrag-folder.sh <folder>: defragment each file under <folder>, one at a time. Stops when the stick has under 2 GiB free.
set -uo pipefail
find "$1" -xdev -type f -print0 | while IFS= read -r -d '' file; do
  free=$(btrfs filesystem usage -b /mnt/apps | awk '/Free \(estimated\)/ {print $3}')
  if [ "$free" -lt $((2 * 1024 * 1024 * 1024)) ]; then echo "STOP: under 2 GiB free before $file"; exit 1; fi
  # -t 32M: rewrite pieces smaller than 32 MiB into pieces of that size; -f: write each file out before the next
  btrfs filesystem defragment -t 32M -f -- "$file" || echo "FAILED: $file"
  btrfs filesystem sync /mnt/apps   # commit, so the old pieces are freed and the next reading of free space is true
done
EOF
sudo chmod 700 /root/defrag-folder.sh
```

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

It commits after every file, so a folder of many small files takes long; the stick rewrites roughly 84 GB in all. The encrypted apps are down meanwhile.

| After a folder | Do |
|---|---|
| "Set shared" fell to near 0 and free space is no lower than before | Next folder |
| "Set shared" barely moved (first folder: this is the trial) | Stop. Step 7 |
| Free space is lower than before the folder, two folders running | Stop. Step 7 |
| The log says `STOP: under 2 GiB free` | Stop. Step 7 |
| `FAILED:` lines | Read the error; a file that cannot be read is a damaged file, for the daily check |

To stop it at any moment: `sudo systemctl stop defrag`. A defragment changes no file's content, so stopping is safe and there is nothing to undo.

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

Steps 7 to 10 change nothing on the stick and can be done days ahead. **Step 11 is the point of no return.** From there the undo is the backup, which is why it is read in full and copied first.

What the backup does not hold, so a reformat loses it:

- Files changed after the last backup (step 10 takes one with the writers stopped).
- What the exclude list names: `grep -v '^#' /opt/stacks/scripts/restic-excludes-local.txt`. By default caches (`**/.cache`, the restic cache), which rebuild.
- The encrypted files themselves. The backup holds the decrypted files and each `gocryptfs.conf`; the folders get new master keys (step 12).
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

The second copy goes on another drive, not `/mnt/backup` (open question: where). With `<copy>` a folder on a drive plugged into pi4:

```bash
sudo rsync -a --info=progress2 /mnt/backup/restic-repo/ <copy>/restic-repo/          # -a: keep owners, modes, times; trailing /: the contents
sudo rsync -a --checksum --dry-run --itemize-changes /mnt/backup/restic-repo/ <copy>/restic-repo/   # reads both sides and compares; must print nothing
cp ~/.restic-password <a place off pi4>           # only if the password manager does not already have it
```

### Step 9. Check `mkfs.btrfs` takes the old UUID

`drive-health.md` documents `mkfs.btrfs -f -U <uuid>` on the drive that already carries that UUID. Some btrfs-progs versions refuse with `non-unique UUID`. Try it on a scratch image, not the stick:

```bash
truncate -s 1G /var/tmp/uuid-test.img
loop=$(sudo losetup -f --show /var/tmp/uuid-test.img)        # the file as a block device
sudo mkfs.btrfs -q "$loop"
sudo mkfs.btrfs -q -f -U "$(sudo blkid -o value -s UUID "$loop")" "$loop"   # the documented form
sudo losetup -d "$loop"; rm /var/tmp/uuid-test.img
```

If the second `mkfs` is refused, step 11's `wipefs` line is required, and the same line goes into `drive-health.md` in its own small commit.

### Step 10. Stop the writers, last backup, record what to compare

```bash
sudo /opt/stacks/scripts/unlock.sh --status                  # lists nothing locked; stop the apps that write first: the owner's stacks in Dockge, then `docker stop copyparty`
sudo systemctl start backup-local                            # minutes: only what changed since step 7
rp local.check                                               # structure only; the new pieces are minutes old
sudo rsync -a /mnt/backup/restic-repo/ <copy>/restic-repo/   # bring the copy up to the same snapshot
rp local.snapshots --latest 1                                # note the ID: step 13 restores it
for folder in appdata stacks files plain; do sudo du -s --apparent-size --block-size=1M /mnt/apps/$folder; sudo find /mnt/apps/$folder -xdev | wc -l; done   # sizes and file counts, to compare after
```

### Step 11. Reformat (owner says go)

```bash
sudo systemctl stop backup-local.timer backup-check.timer disk-check.timer
sudo /opt/stacks/scripts/unlock.sh --lock
docker stop $(docker ps -q)                                  # Caddy, Tinyauth, ntfy and the rest use /mnt/apps/plain; no alerts until step 14
sudo fuser -vm /mnt/apps                                     # must list nothing
sudo systemctl stop mnt-apps.automount mnt-apps.mount
lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE,UUID /dev/sda         # the stick, by size, model and the UUID from step 1; not the backup drive
sudo wipefs -a /dev/sda                                      # -a: erase the old filesystem's signature
sudo mkfs.btrfs -f -L <label> -U <uuid> /dev/sda             # -f: overwrite; -L, -U: the label and UUID from step 1
sudo systemctl start mnt-apps.automount
findmnt -no FSTYPE,UUID /mnt/apps/.                          # btrfs and the old UUID
```

Laptop: `just deploy storage --limit pi4` (creates `appdata`, sets the owner).

### Step 12. Encrypted folders, as in recover.md section 3, step 3

```bash
sudo mkdir -p /mnt/apps/stacks /mnt/apps/files               # appdata exists already
ssh -t pi4                                                   # from the laptop; -t: a terminal for the passphrase
sudo /opt/stacks/scripts/setup-encrypted-folder.sh /mnt/apps/appdata   # then stacks, then files; the same passphrase
```

Owner: save the three new master keys in the password manager and replace the off-host `gocryptfs.conf` copies. All three show `unlocked` in `unlock.sh --status`.

### Step 13. Restore, as in recover.md section 3, step 4

```bash
for name in appdata stacks files; do sudo cp /mnt/apps/.$name.gocryptfs/gocryptfs.conf /root/$name.gocryptfs.conf; done   # the new confs, set aside
# systemd-run: goes on if SSH drops. --no-cache: keep root out of the backup user's cache. --include: only the stick. --target /: back in place. --verify: read each file back
sudo systemd-run --unit=restore --collect resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <snapshot-id> --no-cache --include /mnt/apps --target / --verify
journalctl -fu restore                                       # hours; ends with a summary and no errors
for name in appdata stacks files; do sudo cp /root/$name.gocryptfs.conf /mnt/apps/.$name.gocryptfs/gocryptfs.conf; done   # the new confs back over the restored old ones
```

Checkpoint, before anything starts: the new confs open the restored files.

```bash
sudo /opt/stacks/scripts/unlock.sh --lock
sudo /opt/stacks/scripts/unlock.sh                           # asks for the passphrase; also hands each conf to the backup user
sudo ls /mnt/apps/appdata /mnt/apps/files | head             # real names
# the du and find loop from step 10 again: the same sizes and counts, less what the exclude list names
```

A mismatch stops here: the stick is still only a restore target, and both copies of the backup are intact.

### Step 14. Start everything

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

| Number | Before | Passed |
|---|---|---|
| `du -s` "Set shared" | about 20 GiB | under 0.5 GiB |
| `usage` Data "Used", less the sum of `du -s` "Exclusive" and "Set shared" | about 25 GiB | under 2 GiB |
| `usage` "Free (estimated)" | 4.1 GB | about 116 GiB less what the files reference (about 30 GB if nothing was deleted and restored in full) |
| `usage` "Device unallocated" | | 2 GiB or more |
| Metadata and System profile | | DUP |
| `device stats`, scrub | | all 0, no errors |
| `just backups pi4`, `just disks pi4` | | a backup since the fix; no damaged files |

## Part 4. Commit C and its deploys (only after part 3 passes)

### Commit C. Storage: btrfsmaintenance defragments every btrfs drive weekly

`git revert d74a6e6b` brings b7b245c2 back whole; read the diff against it, then `just check`:

- `ansible/roles/storage/tasks/main.yml`: with btrfs drives, `BTRFS_SCRUB_MOUNTPOINTS` and `BTRFS_DEFRAG_PATHS` are the btrfs mounts joined with `:`, and `BTRFS_DEFRAG_PERIOD` is `weekly`; with none, the three go back to `""`, `""` and `none`.
- `ansible/roles/storage/handlers/main.yml`, `vars/main.yml`: the handler's name and the `btrfs_mounts` comment.
- `docs/drive-health.md`: the switch line names the weekly defragment; the sentence under "Choose btrfs or ext4" (a file rewritten in pieces keeps its old space until defragmented, weekly for files over 1 MB, needing free room the size of the file); the `btrfs-defrag.service` line under "`<mount>` is `<N>`% full".
- No new test: nothing here is a backup, encryption, lockout or secrets risk, and step "Deploy C" reads the result on each host.
- `wc -w docs/drive-health.md`: about 60 words more than after commit B.

The job walks each path with `find -xdev`, so on a host with encrypted folders it works on the `.gocryptfs` files and never enters a gocryptfs mount. Confirm on a host: `grep -n find /usr/share/btrfsmaintenance/btrfs-defrag.sh`.

### Deploy C

pinas first: its drive is the measured good case, and its first run shows how long the job takes.

```bash
just preview storage --limit pinas
just deploy storage --limit pinas
```

On pinas:

```bash
grep -E '^BTRFS_(SCRUB_MOUNTPOINTS|DEFRAG_PATHS|DEFRAG_PERIOD)=' /etc/default/btrfsmaintenance
systemctl list-timers 'btrfs-defrag*' 'btrfs-scrub*' --no-pager      # both scheduled
sudo btrfs filesystem usage -b /mnt/t7 | grep 'Free (estimated)'     # note it
sudo systemctl start --no-block btrfs-defrag.service                 # the weekly job, once, now
journalctl -fu btrfs-defrag
sudo btrfs filesystem usage -b /mnt/t7 | grep 'Free (estimated)'     # the same or more
```

Then pi4, the same six lines with `/mnt/apps`. Stop condition on either host: free space lower after the run. Undo: on that host, set `BTRFS_DEFRAG_PATHS=""` and `BTRFS_DEFRAG_PERIOD="none"` in `/etc/default/btrfsmaintenance` and `sudo systemctl restart btrfsmaintenance-refresh.service`; then revert commit C.

## Part 5. Forced repair test in an encrypted folder (pi4), then clean up

A real checksum failure, on a throwaway btrfs in a file on the backup drive. The stick is never written raw. The scratch filesystem is mounted under `/mnt/apps/plain`, so the nightly backup's path covers it, with its own throwaway gocryptfs folder named by the same rule. Do it in one sitting, well clear of 02:00 and 07:30.

```bash
T=/mnt/apps/plain/disk-check-test
truncate -s 2G /mnt/backup/disk-check-test.img                 # a sparse 2 GiB file: big enough that data is stored once (no second copy to self-heal from)
sudo mkfs.btrfs -q /mnt/backup/disk-check-test.img
sudo mkdir $T && sudo mount -o loop /mnt/backup/disk-check-test.img $T
sudo mkdir $T/.vault.gocryptfs $T/vault
sudo gocryptfs -init -q -extpass 'echo throwaway' $T/.vault.gocryptfs          # -extpass: take the passphrase from this command
sudo gocryptfs -allow_other -extpass 'echo throwaway' $T/.vault.gocryptfs $T/vault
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
sudo gocryptfs -allow_other -extpass 'echo throwaway' $T/.vault.gocryptfs $T/vault
sudo cat $T/vault/throwaway.bin > /dev/null                                    # expected: Input/output error
sudo dmesg | grep 'csum failed' | tail -n 2                                    # the kernel names the loop device and an inode
```

| Run | Expected |
|---|---|
| `sudo /opt/stacks/scripts/disk-check.sh --status` | "Damaged files:" lists `$T/vault/throwaway.bin`, the real name; the scratch mount shows `corruption_errs` |
| `sudo umount $T/vault`, then `--status` again | lists the path under `$T/.vault.gocryptfs/`; then mount the vault again |
| `sudo /opt/stacks/scripts/disk-check.sh` | exits 1 and sends one alert: "Repaired 1 damaged files from the backup: `$T/vault/throwaway.bin`" |
| `sudo sha256sum -c /var/tmp/throwaway.sha256` | OK |
| `sudo btrfs device stats $T`; `ls -A $T/vault` | all 0; no `.disk-check-restore` |

Clean up:

```bash
sudo umount $T/vault && sudo umount $T && sudo rmdir $T
rm /mnt/backup/disk-check-test.img; sudo rm /var/tmp/throwaway.block /var/tmp/throwaway.sha256
```

The test files stay in one snapshot until retention drops it. A row that fails is a bug in commit A: fix it there with a test case, not in this plan.

Then: delete this file and its `TODO.md` line, and delete `<copy>` when its week is up.

## Not done

- No guard, setting or per-host switch for the defragment: ordering covers pi4, and no documented path makes another converted drive.
- No `btrfs-convert` rollback or repair notes kept in the docs.
- No change to restic's rules, the scrub's schedule, or `encrypted_folders`. The extra gocryptfs folder stays the owner's, outside simple-nas.
- No balance on a schedule; one by hand in step 6 only if unallocated space is short.
- No repartitioning of pi4's stick.
- No repair for a damaged `gocryptfs.diriv` or for a locked folder: both stay by-hand alerts.
- No change to `just disks` or to the alert wording.
