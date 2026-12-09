# Move the hosts to `/opt/stacks`, the `stacks` network and systemd timers

> **Status: steps 1-8 done on pi4 and pinas (2026-12-08). Left: step 9, removing the old snapshot groups, after a few weeks (from 2027-01-05). Delete this file then; git history keeps it.** It records one owner's steps, not conventions: the rules are in AGENTS.md and the code.

Waiting on the owner: about 30 minutes per host with every app down, plus one long backup run. Do pi4 first (fewer stacks, no offsite backup), then pinas.

## What changes on a host

| Was | Becomes | Moved by |
|---|---|---|
| `/opt/services` (`stacks_dir`: compose files, `.env` files, `scripts/`) | `/opt/stacks` | you, step 5 |
| `/mnt/backup/service-dumps` (`stack_dumps_dir`) | `/mnt/backup/stack-dumps` | you, step 5 |
| Docker network `services` (`docker_network`) | `stacks` | the deploy makes the new one; you remove the old one, step 7 |
| `backup-services.sh`, `restore-services.sh` in `scripts/` | `backup-stacks.sh`, `restore-stacks.sh` | the deploy writes the new ones; you delete the old ones, step 5 |
| Three lines in root's crontab (`disk-check`, `connectivity-watchdog`, and on pi4 `unlock-alert-boot`) | `disk-check.timer`, `connectivity-watchdog.timer`, `unlock-alert.timer` | you remove the lines, step 3; the deploy installs the timers |

Nothing else moves. App data stays where it is: `/mnt/t7/appdata` and the rest of `/mnt/t7` on pinas; `/mnt/apps/appdata`, `/mnt/apps/plain`, `/mnt/apps/files` and Dockge's own stacks in `/mnt/apps/stacks` on pi4. The restic repository, its password file, the rclone login and the logs keep their paths. No encrypted folder is under `/opt/services` (pi4 lists `/mnt/apps/appdata`, `/mnt/apps/stacks`, `/mnt/apps/files`; pinas lists none), so no gocryptfs mount point or fstab line changes. Neither host's `vars.yml` sets `stacks_dir`, `scripts_dir`, `stack_dumps_dir` or `docker_network` under either name, so both take the new defaults.

Every systemd unit that names a script path (`backup-*.service`, `backup-alert@.service`, `unlock-page@.service`) is a template the deploy writes again with the new path.

## What restic does

- restic groups snapshots by host and paths, and the parent of a backup is the latest snapshot of its group ([restic: File change detection](https://restic.readthedocs.io/en/stable/040_backup.html#file-change-detection)). The dumps folder is one of the local backup's paths, so the first local backup after the move has no parent. **Inferred, the page does not say it outright:** with no parent restic reads every file again, so that run takes as long as a first backup (hours on pinas; the unit allows 23 h, `restic_command_timeout`).
- It stores almost nothing new: "it makes sure the file's content is only stored once in the repository" (same page). Expect `Added to the repository` to be small.
- The retention policy leaves the old groups alone. restic applies a policy "to each group of snapshots individually" ([restic: Removing snapshots according to a policy](https://restic.readthedocs.io/en/stable/060_forget.html#removing-snapshots-according-to-a-policy)), and resticprofile's retention only considers snapshots that include the backup's current paths ([resticprofile: retention, `path`](https://creativeprojects.github.io/resticprofile/reference/profile/retention/index.html)). The old snapshots stay until you remove them (step 9).
- New groups: on both hosts `local` (its paths were `/mnt/<drive>` and `/mnt/backup/service-dumps`). On pinas also `cloud-1` (the dumps) and `cloud-3` (`/opt/services`); `cloud-2` (Copyparty's config) keeps its group.
- Old snapshots restore as before: a snapshot keeps the paths it was made with. Data under `/mnt/...` goes back to its place with the commands in [recover.md](../docs/recover.md). For a file that was under `/opt/services` or `/mnt/backup/service-dumps`, name the old path in `--include` and restore to a scratch folder ([restic: Restoring from backup](https://restic.readthedocs.io/en/stable/050_restore.html)); step 8 does one.

## Laptop, once

1. Merge the branch, then edit `config/`. `just check` fails on a `config/` setting that no role declares, so run it after the edits:

   | File | Old line | New line |
   |---|---|---|
   | `config/host_vars/pi4/vars.yml` | `usb_automount_writable: true` | `usb_automount_writable_enabled: true` |
   | `config/stacks/pics/compose.yml` | `    name: ${DOCKER_NETWORK:-services}` | `    name: ${DOCKER_NETWORK:?}` |

   The second is not needed for the move (pics' `.env.j2` sets `DOCKER_NETWORK`); it removes the old name as a fallback.

   ```bash
   just check
   ```

## On each host

Replace `<host>` with `pi4`, then `pinas`. Steps 2 to 5 and 7 to 9 run on the host over SSH as the ansible user; step 6 on the laptop.

2. Make a fresh backup with the old paths and check the state. On pi4 the folders must be unlocked.

   ```bash
   sudo /opt/services/scripts/unlock.sh --status     # pi4 only: no folder may be locked
   sudo systemctl start backup-local                 # returns when the backup ends
   sudo /opt/services/scripts/backup-stale.py --status
   findmnt -n -o SOURCE -T /opt/services             # the same device as the next line: the move is a rename
   findmnt -n -o SOURCE -T /opt
   ls /opt/stacks                                    # must say "No such file or directory"
   resticprofile -c /opt/services/scripts/profiles.yaml local.snapshots latest   # note the ID: step 8 restores from it
   ```

3. Stop the schedules. The deploy starts the backup timers again.

   ```bash
   sudo systemctl stop 'backup-*.timer'
   pgrep -a restic                                   # must print nothing
   sudo crontab -l > ~/root-crontab.before           # a copy, for the rollback
   # Deletes each "#Ansible: <name>" marker line and the job line after it; other lines stay.
   sudo crontab -l | sed -E '/^#Ansible: (disk-check|connectivity-watchdog|unlock-alert-boot)$/,+1d' | sudo crontab -
   sudo crontab -l                                   # none of the three is left
   ```

4. Stop every deployed stack, Caddy last. `down` removes the containers, so none stays on the old network. The stacks you made in Dockge (pi4) keep running.

   ```bash
   cd /opt/services
   # pinas:
   for s in homepage glances garage pdfquote pics copyparty crafty scrutiny dozzle homebridge backups immich gitea tinyauth cloudflared caddy; do (cd "$s" && docker compose down); done
   # pi4:
   for s in unlock-page copyparty dockge dozzle ntfy backups tinyauth caddy; do (cd "$s" && docker compose down); done
   docker ps --format '{{.Names}}'                   # pinas: nothing. pi4: only your Dockge stacks
   ```

5. Move the two folders and delete the two scripts the deploy writes under new names.

   ```bash
   cd /
   sudo mv /opt/services /opt/stacks
   sudo mv /mnt/backup/service-dumps /mnt/backup/stack-dumps
   sudo rm /opt/stacks/scripts/backup-services.sh /opt/stacks/scripts/restore-services.sh
   ```

6. Laptop: preview, then deploy. The deploy creates the `stacks` network, writes every compose file, script and unit with the new paths, creates every container on the new network and installs the three timers.

   ```bash
   just preview '' --limit <host>
   just deploy '' --limit <host>
   ```

7. Remove the old network. It refuses while a container is still attached; on pi4 that is a Dockge stack that names it.

   ```bash
   docker network rm services
   # If it refuses: which containers hold it
   docker network inspect services --format '{{range .Containers}}{{.Name}} {{end}}'
   # pi4: the Dockge stacks that name the old network (the folder must be unlocked)
   grep -ln 'services' /mnt/apps/stacks/*/compose.yaml
   ```

   **pi4, checked 2026-12-08:** three Dockge stacks join `services` (none was running then); the `grep` above lists them. In each, rename the network key under `networks:` and in every service's `networks:` list from `services` to `stacks` (it is `external: true`, so the key is the network's name). Start them again from Dockge when you want them; until then they would fail to start on the missing network.

8. Check.

   ```bash
   docker ps -a --format '{{.Names}}\t{{.Status}}'   # every container "Up"; none "Restarting", "Created" or "Exited"
   systemctl list-timers 'backup-*' disk-check.timer connectivity-watchdog.timer unlock-alert.timer --all
   sudo systemctl start disk-check && journalctl -u disk-check -n 5 --no-pager
   sudo systemctl start backup-local                 # the long run: every file is read again
   ```

   Then from the laptop `just backups <host>` and `just disks <host>`, and open each app's page (on pinas also the public names through the tunnel; on pi4 send a test alert, [alerts.md](../docs/alerts.md)).

   Restore one file from the snapshot noted in step 2, to a scratch folder:

   ```bash
   mkdir -p /mnt/backup/restore-test
   # --include: the path as it was when the snapshot was made. --target: where to put it (the old path is rebuilt below it)
   resticprofile -c /opt/stacks/scripts/profiles.yaml local.restore <old-snapshot-id> --include /mnt/backup/service-dumps --target /mnt/backup/restore-test
   ls -l /mnt/backup/restore-test/mnt/backup/service-dumps    # pinas: the dumps of that day. pi4 has no dump scripts: pick a file under /mnt/apps instead
   rm -r /mnt/backup/restore-test
   ```

   pinas: the offsite backup runs on Sunday 04:00; to see it sooner, `sudo systemctl start backup-cloud` (it reads `/opt/stacks` and the dumps again; both are small).

9. A few weeks later, when the new groups hold enough history, remove the old groups' snapshots by hand ([backups.md](../docs/backups.md#choose-what-is-backed-up), "Rule order and snapshot groups"). On pinas do the same in the cloud repository with `cloud-1`.

   ```bash
   alias rp='resticprofile -c /opt/stacks/scripts/profiles.yaml'
   rp local.snapshots --group-by host,paths    # one block per group; the old ones name service-dumps or /opt/services
   rp local.forget <snapshot-id> --prune       # once per old snapshot
   ```

## Roll back

Before step 6 (nothing deployed): put it all back and start what was stopped.

```bash
sudo mv /opt/stacks /opt/services
sudo mv /mnt/backup/stack-dumps /mnt/backup/service-dumps
sudo crontab ~/root-crontab.before
sudo systemctl start 'backup-*.timer'
cd /opt/services && for s in */; do [ -f "$s/compose.yml" ] && (cd "$s" && docker compose up -d); done
```

The two deleted scripts come back with the next deploy of the old commit; until then the backup's dump step fails, so deploy.

After step 6: on the laptop check out the commit before the merge and undo the `config/` edits. On the host run steps 4 and 5 backwards (stop the stacks in `/opt/stacks`, move both folders back), then remove what the old code does not know:

```bash
sudo systemctl disable --now disk-check.timer connectivity-watchdog.timer unlock-alert.timer
sudo rm /etc/systemd/system/{disk-check,connectivity-watchdog,unlock-alert}.{service,timer}
sudo systemctl daemon-reload
```

Deploy the old commit (it writes the cron lines, the old scripts and the old paths again), then `docker network rm stacks`. Snapshots made in between stay in the repository as their own group and restore like any other.
