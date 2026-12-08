# TODO

The owner's list: work that needs their time or hardware, or that lives outside this repo. Each item ends with what it waits for. Delete an item when it is done; facts and decisions belong in the docs, not here. Open plans: [plans/](./plans/).

- Restore a Garage metadata dump into a scratch Garage ([recover.md](./docs/recover.md#garage)) — waits for: a quiet hour.
- Restore a Gitea dump into a scratch Gitea: `restore-services.sh` rebuilds the database from the dump's `gitea-db.sql` ([recover.md](./docs/recover.md#gitea)) — waits for: a quiet hour.
- Copyparty's share links: if `docker exec copyparty find /cfg /hist -name shares.db` finds it under `/cfg/copyparty`, the backup leaves it out (`ansible/stacks/copyparty/backup-exclude.j2`) and a restore loses every share link — waits for: a minute on the host.
- Copyparty thumbnails for real NEF and HEIC files — waits for: opening a few in the web UI.
- Drive unplug tests: boot with a drive unplugged, unplug one while running, run a backup with the backup drive unplugged ([docs/drives.md](./docs/drives.md#how-it-works)) — waits for: someone at the host.
- A USB drive plugged into a host with `usb_automount_enabled: true` appears under `/run/media/system/<label>` and in Copyparty's `/drives` — waits for: a plug-in.
- The direct Ethernet link on Ubuntu Server ([network.md](./docs/network.md#set-up-a-direct-ethernet-link)) — waits for: an Ubuntu Server host and a cable to a laptop.
- Delete the stale `pi-nas-runner` entry in Gitea — waits for: a few minutes in Gitea's admin page.
- Drive migration: [plans/drive-migration.md](./plans/drive-migration.md) — waits for: the new drive passing its vetting.
- Encryption at rest: run each folder's real workload through a mounted folder on pi4 before listing it, starting with `stacks` (writes ran at 3 to 5 MB/s in a plain copy test; [encryption.md](./docs/encryption.md#which-folders-to-list)) — waits for: choosing which folders to list.
- Encryption at rest ([encryption.md](./docs/encryption.md)): open the folder on a Mac (gocryptfs and macFUSE) before real data goes in — waits for: a spare drive.
