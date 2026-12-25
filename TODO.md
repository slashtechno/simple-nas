# TODO

The owner's list: work that needs their time or hardware, or that lives outside this repo. Each item ends with what it waits for. Delete an item when it is done; facts and decisions belong in the docs, not here. Open plans: [plans/](./plans/).

- Restore a Garage metadata dump into a scratch Garage ([recover.md](./docs/recover.md#garage)) — waits for: a quiet hour.
- Copyparty thumbnails for real NEF and HEIC files — waits for: opening a few in the web UI.
- Drive unplug tests: boot with a drive unplugged, unplug one while running, run a backup with the backup drive unplugged ([docs/drives.md](./docs/drives.md#how-it-works)) — waits for: someone at the host.
- A USB drive plugged into a host with `usb_automount_enabled: true` appears under `/run/media/system/<label>` and in Copyparty's `/drives` — waits for: a plug-in.
- The direct Ethernet link on Ubuntu Server ([network.md](./docs/network.md#set-up-a-direct-ethernet-link)) — waits for: an Ubuntu Server host and a cable to a laptop.
- Delete the stale `pi-nas-runner` entry in Gitea — waits for: a few minutes in Gitea's admin page.
- pi4's stick after the weekly defragment: with the folders locked, `sudo btrfs filesystem du -s /mnt/fast` shows Set shared under 0.5 GiB, and Data Used in `sudo btrfs filesystem usage /mnt/fast` is less than 2 GiB above the sum of Exclusive and Set shared (they were 1.4 and 4.2 GiB on 2026-12-18) — waits for: a quiet moment on pi4.
- Drive migration: [plans/drive-migration.md](./plans/drive-migration.md) — waits for: the new drive passing its vetting.
- Encryption at rest ([encryption.md](./docs/encryption.md)): open the folder on a Mac (gocryptfs and macFUSE) — waits for: a spare drive.
- The direct link between two hosts ([network.md](./docs/network.md#set-up-a-direct-ethernet-link)): deploy `base` on both over Wi-Fi, replug the cable, then `ssh <user>@<host>.local` from the laptop and `tailscale ping` between the hosts shows the cable's address — waits for: a deploy and a cable between the two Pis.
- A Copyparty remote ([README](./ansible/stacks/copyparty/README.md#show-another-servers-folders)): the other server's folders open at `/<name>`, also after a reboot of either host — waits for: a deploy on both hosts.
