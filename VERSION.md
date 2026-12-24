# HOST TRIM

A smaller host half: the host roles, the tools, the `just` recipes, the tests and their docs. The apps (`ansible/stacks`, `roles/stacks`) are unchanged except for a few small lines the backup items needed, so this branch merges into whichever app version you pick.

**Nothing here has run on a host.** `just check` passes; the items marked "try first" below change something only a host can show.

One commit per item, labelled with its number. To drop one: `git revert <commit>`. The last column says which others then need care.

## What each item changes for you

### Tools and checks

| Item | For you | Risk | Drop it alone? |
|---|---|---|---|
| T2 | `ansible-playbook site.yml --tags immich --limit pinas` works as typed in `ansible/`: the vault password file is in `ansible.cfg`. A tag that names nothing stops the play with the valid ones explained. `just` stays the short form | None on hosts | Yes |
| T5 | A misspelt setting in `config/` is named before each `just deploy` and `just preview` (a warning, it does not stop), and fails `just check` | None on hosts | Yes |
| T9 | The image platform checker is gone. An image with no build for your Pi stops the deploy at the pull instead | An update may fail later than before, still before the old container is replaced | Yes |
| T10 | `just settings <word>` prints plain text and needs only Python | None | Yes |
| T3 (in B4's commit) | One coverage test of 100 lines instead of 245 lines of drive layouts | Fewer layouts rendered in tests | With B4 |
| H9 | The "still an example value" error lists the secrets by name | None | Yes |

### The host

| Item | For you | Risk | Drop it alone? |
|---|---|---|---|
| H1 | `unlock.sh`, `alert.sh`, `disk-check.sh` and five more are ordinary bash files you can read, run and edit in `ansible/roles/*/files/`. The folders to unlock are in `/opt/stacks/scripts/encrypted-folders`, the alert addresses in `alert.conf`. How full a drive may get, and the watchdog's numbers, are at the top of their script | **Medium, try first.** Unlocking is what every encrypted app waits for | Before H10 and B1, B2 |
| H4 | `docker_options` is `/etc/docker/daemon.json`, word for word. Any Docker option works without a new setting | Low. Moving Docker's storage takes one more line by hand, for containerd | Yes |
| H5 | Tailscale is installed by Tailscale's own command. One third-party collection fewer | None on a host that has Tailscale (skipped). **Not tried on a new host** | Yes |
| H7 | `pi_enabled` is `true` or `false`, and the role is one file | Low: it edits the boot line. The preview must show no change | Yes |
| H8 | `reserved_percent` is gone; one `tune2fs` command in [drives.md](docs/drives.md) sets it once per drive | None: the drives keep what they have | Yes |
| H10 | Paths such as `/opt/stacks/scripts` are fixed, as the docs already assumed; seven systemd units are plain files | None: the files come out the same | After H1 |
| H11 | Ghostty installs its own terminal entry when you `ssh`, with one line in its config | None | Yes |

### Backups

| Item | For you | Risk | Drop it alone? |
|---|---|---|---|
| B4 | What is backed up is a plain list of paths. What is left out is one list, `restic_extra_excludes`, in restic's own syntax. The `"- "` and `"- !"` lines are gone | Low. Compare the exclude lists once (below) | Before B7 |
| B7 | One file removes the jobs that are off | Low | Yes |
| B6 | Google Drive's request limit is one environment line | Low: check one cloud run | Yes |
| B5 | systemd lets the backup job read root-only files, so there is no second restic binary on the host. A backup run by hand with `resticprofile` cannot read them: start the job instead | **Medium, try first.** If the permission does not arrive, every run ends with exit 3. The snapshot is still saved and old ones are kept | Yes |
| B2 | One script does the checks and the dumps. A failed dump alerts at once, and the backup counts as good | Low | With B1 |
| B1 | A job that succeeds touches a file in `/var/lib/backup`; `ls -l` there answers "when did it last work". `just backups` also lists this week's alerts. A failure alert quotes the log | **Medium, try first.** A broken check is silent | With B2 |

## Settings to change in `config/`

`just preview` names each of these it finds.

| Remove | Instead |
|---|---|
| `docker_log_opts`, `docker_data_root` | `docker_options`, all its lines ([drives.md](docs/drives.md#move-dockers-storage)) |
| `pi_enabled: auto` | delete the line, or `true` |
| `pi_cmdline_file`, `journal_storage`, `zram_writeback_enabled`, `stacks_dir`, `scripts_dir`, `stack_dump_scripts_dir`, `encryption_hooks_dir` | nothing: fixed. If you moved `stacks_dir` or `scripts_dir`, do not merge H10 |
| `reserved_percent` on a drive | nothing: the drive remembers it |
| `drive_full_percent`, `connectivity_watchdog_*` other than `_enabled` | the top of the script |
| `restic_local_rules`, `restic_cloud_rules` and their `_extra_` forms | `restic_*_paths`, `restic_*_extra_paths` for paths, `restic_extra_excludes` for the rest, without the `"- "` |
| `restic_command_timeout`, `restic_cloud_rclone_args`, `backup_read_all_files_enabled`, `backup_logs_dir`, `backup_status_file` | nothing |

## Move a host over, in this order

One host at a time, the one without encrypted folders first. Do it when no backup is running, and be there: do not start in the evening before a night backup.

1. Before merging, on the old version: every line must say `ok`. Do not go on with a late or failed backup.

   ```bash
   just backups pinas
   ```

2. Keep the old exclude lists to compare, on the host:

   ```bash
   mkdir -p ~/old && cp /opt/stacks/scripts/restic-excludes-*.txt ~/old/
   ```

3. Merge, change the settings above, and read the preview. Expect no change to `/etc/docker/daemon.json`, `/boot/firmware/cmdline.txt`, the journald drop-in or fstab. A changed `daemon.json` restarts Docker.

   ```bash
   just preview '' --limit pinas
   ```

4. Tell the new check when the backups last ran, or it alerts "never" the next morning. Only because step 1 said `ok`. On the host, as the Ansible user, and only the jobs this host has:

   ```bash
   sudo install -d -o "$USER" -g "$USER" /var/lib/backup                 # -d: a folder; -o, -g: its owner
   touch /var/lib/backup/backup-local /var/lib/backup/backup-check       # and backup-cloud
   ```

5. Deploy everything, so `backup` and the `backups` page change together.

   ```bash
   just deploy '' --limit pinas
   ```

6. Compare the exclude lists. The new one holds both old ones plus `**/.cache`; nothing else may differ.

   ```bash
   diff <(grep -hv '^#' ~/old/*.txt | sort -u) <(grep -v '^#' /opt/stacks/scripts/restic-excludes.txt | sort -u)
   ```

7. Send a test alert and run a backup. It must end without exit 3 (B5).

   ```bash
   /opt/stacks/scripts/alert.sh system test "test alert" "hello"
   sudo systemctl start backup-local; systemctl show -P Result backup-local   # prints success
   journalctl -u backup-local -n 50                                           # the dumps ran, and no "permission denied"
   ```

8. Force one failure and check that the alert names the reason (B1). `backup-check` is safe to fail: it only reads.

   ```bash
   sudo mv ~/.restic-password ~/.restic-password.off
   sudo systemctl start backup-check                    # fails: no password file
   sudo mv ~/.restic-password.off ~/.restic-password
   sudo systemctl reset-failed backup-check             # clear the failed state
   ```

9. On the host with encrypted folders: one lock, then one unlock, from a terminal and from the unlock page (H1).

   ```bash
   just lock pinas && just encryption-status pinas && just unlock pinas
   ```

   If `unlock.sh` itself does not work, this mounts one folder by hand, on the host:

   ```bash
   sudo gocryptfs -allow_other /mnt/data/.photos.gocryptfs /mnt/data/photos   # -allow_other: containers may read it
   ```

10. After one good `backup-cloud` too (start it by hand, or wait for Sunday), delete what nothing uses. Until then `/usr/local/bin/restic-backup` is the way back if B5 fails.

    ```bash
    cd /opt/stacks/scripts && rm -f backup-stacks.sh backup-after.sh backup-stale.py restic-excludes-local.txt restic-excludes-cloud.txt
    sudo rm -f /usr/local/bin/restic-backup /etc/terminfo/x/xterm-ghostty /usr/local/share/xterm-ghostty.terminfo
    rm -rf ~/old /mnt/backup/logs /mnt/backup/stack-dumps/.failed-dumps   # a cloud-only host: /var/lib/backup-work/...
    ```

    Then delete `diff: false` and its comment from "Install the alert script" in `ansible/roles/base/tasks/alerts.yml`: it only keeps the tokens in the old `alert.sh` out of the first preview.

If backups fail with exit 3 after step 7, revert B5 and deploy `backup`: `git revert` that one commit brings the old binary back.

## Left out on purpose

- The hook that runs a skipped backup after an unlock stays: without it the encrypted host could go another day unsaved.
- H2, H3, H6, T1, T4, T6 and the B items not listed were for the app versions, yours to decide, or refused by the reviewers.
