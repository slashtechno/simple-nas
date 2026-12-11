# TODO

The owner's list: work that needs their time or hardware, or that lives outside this repo. Each item ends with what it waits for. Delete an item when it is done; facts and decisions belong in the docs, not here. Open plans: [plans/](./plans/).

- Restore a Garage metadata dump into a scratch Garage ([recover.md](./docs/recover.md#garage)) — waits for: a quiet hour.
- Copyparty thumbnails for real NEF and HEIC files — waits for: opening a few in the web UI.
- Drive unplug tests: boot with a drive unplugged, unplug one while running, run a backup with the backup drive unplugged ([docs/drives.md](./docs/drives.md#how-it-works)) — waits for: someone at the host.
- A USB drive plugged into a host with `usb_automount_enabled: true` appears under `/run/media/system/<label>` and in Copyparty's `/drives` — waits for: a plug-in.
- The direct Ethernet link on Ubuntu Server ([network.md](./docs/network.md#set-up-a-direct-ethernet-link)) — waits for: an Ubuntu Server host and a cable to a laptop.
- Delete the stale `pi-nas-runner` entry in Gitea — waits for: a few minutes in Gitea's admin page.
- Drive migration: [plans/drive-migration.md](./plans/drive-migration.md) — waits for: the new drive passing its vetting.
- Encryption at rest ([encryption.md](./docs/encryption.md)): open the folder on a Mac (gocryptfs and macFUSE) before real data goes in — waits for: a spare drive.
- pi4's data stick (`/mnt/apps`, ext4) to btrfs, so changed bytes are noticed and repaired ([drives.md](./docs/drives.md#move-an-ext4-drive-to-btrfs); the copy route through the WD drive) — waits for: a day the pi4 apps can be down.
- pi4: two files the stick damaged (the nightly backup's exit-3 log names them) are good only in snapshots from 2026-12-07 and older, which expire once backups run clean; restore them ([recover.md](./docs/recover.md#1-restore-files-or-a-folder), about 13 hours) or delete them — waits for: deciding, before about 2026-12-21.
- A second remote for `config/` off the NAS (its only remote is the Gitea on pinas; [config.md](./docs/config.md#keep-config-in-git)) — waits for: choosing where.
