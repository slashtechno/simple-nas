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
- pi4: one restored file (14 GiB, verified) waits in `/mnt/backup/restore-staging` for room on the stick; copy it into its folder under `/mnt/apps/files`, `cmp` it against the staging copy, then delete the staging folder, which the backup drive needs back — waits for: freeing about 6 GiB on the stick.
- A second remote for `config/` off the NAS (its only remote is the Gitea on pinas; [config.md](./docs/config.md#keep-config-in-git)) — waits for: choosing where.
