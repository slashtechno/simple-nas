# A dump folder per app

> **Status: active plan. Delete this file when done; git history keeps it.** It records one owner's steps, not conventions: the rules are in AGENTS.md and the code.

Waiting until pinas can have a full deploy. pi4 has no app with a `dump.sh`, so there only step 3 is left, without its `mv` line. The backup runs `/opt/stacks/<app>/dump.sh` and keeps the dumps in `stack-dumps/<app>/`. A host deployed before this has the scripts in `/opt/stacks/scripts/dump.d` and the dumps directly in `stack-dumps`.

**The first deploy of each host must be a full one.** Any smaller one (`just deploy immich`, `just deploy backup`) installs the new `backup-before.sh`, which then finds no `dump.sh` for the other apps, and **backs up without a new dump of their databases and without an alert**. If the full deploy stops halfway, fix it and run it again before the next backup, at 02:00.

For each host:

1. Unlock it if it has encrypted folders, then deploy everything:

   ```bash
   just deploy '' --limit <host>
   ```

   An app you [run by hand](../docs/deploy.md#run-an-app-by-hand) gets no `dump.sh` from the deploy: copy it from its folder on the laptop into `/opt/stacks/<app>`.

2. On the server, run a backup, and check that every app with a `dump.sh` has a new dump that is not almost empty:

   ```bash
   ls /opt/stacks/*/dump.sh                 # the apps that must have a dump
   sudo systemctl start backup-local        # returns when it is done
   resticprofile -v -c /opt/stacks/scripts/profiles.yaml local.snapshots | grep 'using restic'   # -v: also name the restic it runs; 0.20.0
   ls -lh /mnt/backup/stack-dumps/*/        # stack_dumps_dir, if the host sets it
   ```

3. Only then move the old dumps into the folders (this needs app names where none starts with another's name and a `-`), and delete the old scripts and the distribution's restic:

   ```bash
   cd /mnt/backup/stack-dumps               # stack_dumps_dir, if the host sets it
   for app in */; do app=${app%/}; find . -maxdepth 1 -type f -name "$app-*" -exec mv -n -t "$app" {} +; done
   ls -l                                    # only folders are left; a file here is a dump of an app that is gone
   rm -r /opt/stacks/scripts/dump.d
   sudo apt remove restic
   ```

   The next backup keeps the newest three in each folder.
