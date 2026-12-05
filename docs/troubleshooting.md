# Troubleshooting

## A host dropped off the network

You cannot reach the host by SSH or its web names. Try each way in, in order, and stop when one works:

1. **Tailscale.** If the host is online by any route (home Wi-Fi, a phone hotspot), `ssh <user>@<tailscale name>` reaches it from anywhere.
2. **Direct Ethernet link**, if `direct_link_enabled`: a cable between your laptop and the host, then `ssh <user>@10.10.20.1` (the default `direct_link_ip`).
3. **Local console:** a monitor and keyboard.

Once logged in:

```bash
nmcli con show                 # saved profiles, and which are active
nmcli device wifi list         # networks the host can see right now
nmcli con up "<home profile>"  # switch to home Wi-Fi
```

Turn off key expiry for each server in the Tailscale admin console, or an expired node key (180 days) locks a headless host out.

<details>
<summary>How the host picks a network</summary>

- NetworkManager's `autoconnect-priority` chooses among saved networks in range. It does not check for internet: with home Wi-Fi up and the ISP down, the host stays on home Wi-Fi.
- Autoconnect does not replace an active profile, so a host on a hotspot stays there when home Wi-Fi returns. Switch it back with `nmcli con up` over Tailscale.
- The direct link is a static profile with no gateway, so it is up whenever the cable is in, alongside Wi-Fi.
- A host that keeps a Wi-Fi address while every connection fails is what `connectivity_watchdog_enabled` is for: it reconnects and logs to `journalctl -t connectivity`.

</details>

## Changing network settings safely

Before changing what touches the connection Ansible uses (Wi-Fi, the direct link, Wi-Fi power saving), have a second way in (Tailscale or the direct link), and preview first:

```bash
just preview base --limit <host>   # base holds the network settings; --limit: this host only
```

<details>
<summary>Why</summary>

A deploy that breaks the only connection it runs over leaves the host reachable only from its console. The deploy refuses to put the direct link on the port the host is managed over.

</details>

## A drive will not mount

`systemctl status mnt-<name>.mount` says `probably corrupted filesystem` and `dmesg | grep EXT4` shows `error loading journal`, usually after the drive dropped off USB mid-write. Containers then write to the root drive. On the host:

1. Stop the stacks that use the drive (`docker compose down` in their folders under `/opt/services`).
2. Check, then repair:

   ```bash
   sudo e2fsck -fn /dev/disk/by-uuid/<uuid>   # -f: check even if marked clean; -n: change nothing
   sudo e2fsck -fy /dev/disk/by-uuid/<uuid>   # -y: repair, answering yes to every fix
   ```

3. Mount it and look:

   ```bash
   sudo systemctl reset-failed mnt-<name>.mount mnt-<name>.automount   # clear systemd's give-up state
   sudo systemctl restart mnt-<name>.automount
   ls <mount>
   ```

4. Start the stacks again (`just deploy '' --limit <host>`). Files they wrote to the root drive meanwhile sit under the mount point: remove them after `sudo umount <mount>`.

**A btrfs drive** that logs `parent transid verify failed` or will not mount lost writes it had confirmed, usually in a
power cut. Do not run `btrfs check --repair`. Mount it read-only with `sudo mount -o ro,rescue=all /dev/disk/by-uuid/<uuid> /mnt/rescue`,
copy off anything newer than the last backup (this skips the checksums, so those copies are unverified), then reformat and restore ([move an ext4 drive to btrfs](./drives.md#move-an-ext4-drive-to-btrfs)
has the restore steps).

For worse damage, restore from a backup ([backups.md](./backups.md)). An exFAT drive has no journal: `fsck.exfat -n /dev/sdX1` (or `diskutil verifyVolume` on a Mac) only reads, `-y` repairs.

<details>
<summary>Why</summary>

The repair discards a journal that fails its checksum, losing the writes since the last good mount. systemd gives up the automount after five failed mounts in 10 seconds, leaving a plain folder ([how a drive is mounted](./drives.md#how-a-drive-is-mounted)).

</details>

## A filesystem reported errors

The alert "Disk errors on <host>" says what it found. It repeats every morning until fixed. On the host:

**Only "disk errors in the kernel log", no filesystem named:** the drive, its cable or USB bridge, or power misbehaved,
and no filesystem recorded damage. Check [SMART](./drives.md#drive-damage-and-wear) (counter 199 means the cable or
bridge) and the power. Nothing needs repairing; the alert stops a day after the errors do.

**A btrfs drive "has recorded errors":** some files went bad. The drive stays usable.

1. List the damaged files (paths are relative to the drive's mount point):

   ```bash
   sudo journalctl -k -g 'checksum error' --since -40d   # -k: kernel log; -g: only matching lines
   ```

   Nothing listed: run `sudo btrfs scrub start -B <mount>` (`-B`: wait, then print a summary) and look again.

2. Restore each file from the backup. restic keeps the good copy of a file that went bad without being changed:

   ```bash
   sudo rm '<mount>/<path>'    # the damaged file
   sudo resticprofile -c /opt/services/scripts/profiles.yaml local.restore latest --include '<mount>/<path>' --target / --verify
   # --include: just this file (repeat it for several); --target /: back to its own place; --verify: re-read what was written
   ```

   If the restore reports an error for the file, use an older snapshot ID from `rp local.snapshots` in place of `latest`.

3. Reset the error counters, so the alert stops, and check the drive is clean:

   ```bash
   sudo btrfs device stats -z <mount>    # -z: print and reset the counters
   sudo btrfs scrub start -B <mount>     # must end with no errors
   ```

A drive that keeps finding new damaged files is failing: read its [SMART](./drives.md#drive-damage-and-wear) and plan to replace it.

**An ext4 drive "has recorded filesystem errors":** the drive is read-only (its apps fail to write).

1. Find the drive and read its health: `dmesg | grep -iE "I/O error|EXT4-fs"` names the device (`sda`), and
   [SMART](./drives.md#drive-damage-and-wear) says whether the drive itself is failing.
2. Stop the stacks that use it, unmount it, then check and repair as in [a drive will not mount](#a-drive-will-not-mount)
   (step 2). The repair clears the error count, which stops the alert.
3. Run a backup and look at what changed: a file the repair emptied or moved to `lost+found` shows as modified or removed
   ([inspect a snapshot](./backups.md#inspecting-a-snapshot)). Restore those from an older snapshot.

**The root drive:** reboot. The boot-time check repairs a root filesystem marked with errors when the last field of its
`/etc/fstab` line is 1 and the kernel command line has `fsck.repair=yes`, as on Raspberry Pi OS
(`grep ' / ' /etc/fstab; cat /proc/cmdline`). Without `fsck.repair=yes` the boot stops at a prompt on the screen.

<details>
<summary>Why</summary>

The daily check (`disk-check.sh`, 07:30) reads three things. ext4 stores a count of the errors it found on the drive
until `e2fsck` clears it. btrfs keeps per-drive error counters until `btrfs device stats -z`. The kernel log shows disk
errors from the last day. A btrfs scrub logs each damaged file's path; an app's read of one logs only an inode number, so
step 1 may need the scrub.

</details>

## A drive is missing

Paths on the drive hang for 30 seconds, then fail with `No such device`, and the containers using it are down. Plug it back in, then start the stacks:

```bash
just deploy '' --limit <host>   # '': every role and stack, on this host only
```

If every access returns an I/O error instead, a process still held the drive when it was pulled: run `sudo umount -l <mount>` (lazy unmount) or reboot, then deploy.

<details>
<summary>What happens with a drive missing</summary>

- **At boot:** the host starts; containers whose data is on the drive fail to start, and nothing is written under the mount point.
- **Drive returns:** the next access mounts it, but containers stay down until started again.
- **Backup drive only:** the services keep running; the backups refuse to run ([below](#the-backup-drive-disconnected)).

</details>

## The backup drive disconnected

A backup job fails (an alert, or `just backups <host>`) and its log says the drive `is not a mounted filesystem`. Plug it back in; the next run mounts it. To check now:

```bash
mountpoint /mnt/backup/.                      # the trailing /. mounts it, or fails if it is missing
systemctl status mnt-backup.automount
journalctl -u backup-local                    # the failed run's log
```

If it keeps dropping out, look at power. On a Raspberry Pi:

```bash
vcgencmd get_throttled                                  # 0x0 means no under-voltage
dmesg | grep -iE 'sdb|voltage|over-current'             # over-current: the USB ports' own limit
```

<details>
<summary>Why the backup stops</summary>

Before each backup, a script checks that the backup drive, every `fast` or `primary` drive and every encrypted folder are mounted, and stops the run otherwise. An empty-folder snapshot would push good ones out of retention. Several drives dropping together on a bus-powered host is the usual power fault; a powered hub fixes it.

</details>

## Tinyauth is down

The web names behind the login do not open. Find the cause, then redeploy it:

```bash
docker ps -a --filter name=tinyauth   # is it running, restarting or stopped?
docker logs tinyauth                  # why
just deploy tinyauth --limit <host>
```

While it is down:

- **A stack with a host port** (Copyparty, Crafty, Garage, Gitea, Immich, ntfy: the `<name>_port` settings) opens on `http://<host>:<port>`, past Tinyauth, with the app's own login.
- **Encrypted folders:** the unlock page is behind the login too, so run `just unlock <host>`.

<details>
<summary>Why</summary>

Caddy checks every name labelled `caddy.import: tinyauth_forwarder` with Tinyauth first. A host port skips Caddy ([web-and-login.md](./web-and-login.md)).

</details>

## Memory is running out

Load average far above the core count, SSH that stalls, or kills in `journalctl -k | grep -i "out of memory"`. Check:

| Command | Shows |
|---|---|
| `free -m` | RAM and swap in use |
| `zramctl` | zram size, data held and its compressed size (`COMPR`) |
| `journalctl -b -1 -k \| grep -E "Out of memory\|Free swap"` | kills in the previous boot, and whether swap was full |
| `docker info 2>&1 \| grep -i "memory limit"` | `No memory limit support` means limits are not enforced |
| `docker inspect <container> --format '{{.HostConfig.Memory}}'` | `0` means that container has no limit |

Then take a stack out of `stacks`, cap one (`crafty_memory_limit`, `immich_machine_learning_memory_limit`), or set `zram_enabled: true` for compressed swap ([operate.md](./operate.md)).

<details>
<summary>Why limits can be ignored</summary>

A Raspberry Pi starts with the memory cgroup off, so Docker cannot enforce a limit. With `pi_enabled: auto` the deploy turns it on in `cmdline.txt`. It takes a reboot, then `just deploy <stack> -e docker_recreate=always`: a container created while it was off stored no limit.

</details>

## A deploy or preview fails

Read the last red message: the checks name the setting or file to fix.

- **`No tag '<name>' in site.yml`:** the tag matches no role or stack; the message lists the valid ones.
- **Flags with no tag:** pass an empty tag first: `just deploy '' --limit <host>`.
- **A setting is missing or wrong:** `just settings <word>` shows its comment, default and your value.
- **`secrets: ... changed both here and on <host>`:** a config file changed here and on another laptop. `just secrets diff` shows which; `just secrets pull --force` takes the host's copy (yours goes to `config/.sync-backup/`), `push --force` uploads yours.
- **A container in a locked encrypted folder:** see [encryption.md](./encryption.md#containers-and-locked-folders).

<details>
<summary>Why</summary>

Ansible runs nothing for an unknown tag and exits successfully, so the recipes check the tag first. A host unreachable during the config sync is skipped, not failed. A preview does not start a stack new to the host.

</details>
