# Set up

Steps 1 to 6 take a fresh clone to a host running its stacks, the first host or the next. Day-to-day: [operate.md](./operate.md).

## You need

- **A laptop** with Python 3 and these (`rclone` only for the Google Drive backup; `just check` also needs the Docker CLI):

  ```bash
  brew install ansible just uv rclone   # macOS
  uv tool install ansible               # Linux: Ansible this way, the others from your package manager
  ```

  A deploy failing on `password_hash` needs `pip install passlib bcrypt` in Ansible's Python.
- **A host** on a Debian-family OS (Raspberry Pi OS, Debian, Ubuntu) with SSH, Python and your SSH key, and no Docker snap.
  Enough RAM for what you run ([memory limits](#memory-limits)).
- **For `https://` names:** a domain on Cloudflare, an API token with Zone:DNS:Edit and the zone ID ([web-and-login.md](./web-and-login.md)).
- **A Tailscale account**, and a password manager.

## 1. Install the OS and add the host

Install the OS on the host's root drive with SSH and your key (Raspberry Pi Imager sets both for a Pi). Then, on the laptop:

```bash
git clone <this repo> simple-nas && cd simple-nas
just deps            # install the Ansible collections and roles
just setup pinas     # pinas: the host's nickname, your choice
```

`just setup` makes `config/` from `config.example/`, both `vault.yml` files with random secrets, and `config/.vault-pass`.
Rerunning it adds only what is missing. **Copy `.vault-pass` into your password manager now:** without it neither the
vault nor the backups open.

In `config/inventory.yml`, replace the example `pi` entry with your host, under the name you gave `just setup`. Use its
LAN address as `ansible_host` for now.

## 2. Fill in your values

- `config/group_vars/all/vars.yml` (every host): `timezone`, `ssh_authorized_keys`, `cloudflare_zones`.
- `config/host_vars/pinas/vars.yml`: `drives` ([drives.md](./drives.md)), `encrypted_folders` if any
  ([which folders](./encryption.md#which-folders-to-list)) and the parts it runs ([Pick what you use](#pick-what-you-use)):

  ```yaml
  stacks: [caddy, tinyauth, ntfy, dozzle, immich, copyparty, homepage]   # caddy first, homepage last
  caddy_private_domains: [pinas.example.com]
  backup_local_enabled: true
  ```

- **Secrets:** `just setup` ends with a list of the ones it cannot make up (account names, Cloudflare, Google Drive,
  `vault_copyparty_accounts`). Add those your stacks use; the comments in `config.example/`'s vaults explain each.

  ```bash
  just edit vault --all          # secrets every host shares
  just edit vault --host pinas   # this host's secrets
  ```

`just settings <word>` finds a setting, its default and its comment ([Settings](./operate.md#settings)).

## 3. Prepare the host

```bash
just deploy storage,base,tailscale --limit pinas -K   # -K asks for sudo; base installs passwordless sudo, so later runs skip it
ssh <user>@<LAN address> sudo tailscale up            # open the link it prints
```

Then set `ansible_host` to the host's tailnet name (`pinas.<tailnet>.ts.net`), which works from any network, and turn
off the host's key expiry in the Tailscale admin console. SSH refuses a reinstalled host: [Rare commands](./operate.md#rare-commands).

## 4. Create the encrypted folders

Skip this without `encrypted_folders`. Do it before any stack writes into them.

```bash
just deploy encryption --limit pinas
```

Create each listed folder that does not exist yet (`sudo mkdir -p <folder>` on the host), then
[set up each folder](./encryption.md#set-up-a-folder).

## 5. Deploy

```bash
just deploy '' --limit pinas   # '': every role and stack
```

Caddy stops this until the host has joined the tailnet. Then reboot once: the drive guard ([drives.md](./drives.md)) and a
Pi's memory cgroup start at boot. With encrypted folders, unlock after every boot:

```bash
ssh <user>@<host> sudo reboot
just unlock pinas   # asks for the passphrase
```

## 6. Check it

- From a device on the tailnet, open `https://<stack>.pinas.example.com` ([web-and-login.md](./web-and-login.md)): Tinyauth asks first.
- Dockge wants an account of its own on the first visit. Create it, then `just deploy dockge --limit pinas`: Tinyauth
  is then its only login.
- `just backups pinas` lists the backup jobs. Run one and practise a restore ([status](./backups.md#checking-backup-status),
  [restore](./backups.md#restore-files)).
- Send a test alert ([Alerts](./operate.md#alerts)).

## Pick what you use

Two kinds of parts, both set in the host's `host_vars/<host>/vars.yml`:

- **Host roles**, each a switch. Off, a deploy removes the files the role wrote ([Switch a part off](./operate.md#switch-a-part-off)).

  | Setting | Default | Part |
  |---|---|---|
  | `storage_enabled` | `true` | mounts `drives` |
  | `tailscale_enabled` | `true` | Tailscale ([exit node](#tailscale-exit-node)) |
  | `pi_enabled` | `auto` | Pi tuning, only on a Pi ([memory limits](#memory-limits)); `false` is off |
  | `zram_enabled` | `false` | [swap](#swap) |
  | `connectivity_watchdog_enabled` | `false` | [watchdog](#connectivity-watchdog) |
  | `wifi_powersave_off_enabled`, `direct_link_enabled` | `false` | [Wi-Fi](#wi-fi-power-saving), [direct link](#direct-ethernet-link) |
  | `encrypted_folders` | `[]` | [encryption.md](./encryption.md) |
  | `backup_local_enabled`, `backup_cloud_enabled` | `false` | [backups.md](./backups.md) |

- **Stacks:** the `stacks` list, run in order: shipped ones from `ansible/stacks/`, your own from `config/stacks/`
  ([extending.md](./extending.md)). Taking one out does not stop it: [Stop a stack](./operate.md#stop-a-stack).

**Tailscale and backups only:** drives, remote access and a daily backup of the data drive; no stacks.

```yaml
pi_enabled: false            # on a Pi: no kernel command line change (it also takes out an earlier one)
backup_local_enabled: true
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data, roles: [fast, primary] }
  - { uuid: "2222-BBBB", mount: /mnt/backup, roles: [backup] }   # the backup drive needs a uuid
```

**Dockge and Cloudflare:** your compose stacks in Dockge, public names through the tunnel. Dockge has no port of its own,
so Caddy and Tinyauth come too (with `cloudflare_zones` and the Cloudflare secrets).

```yaml
stacks: [caddy, tinyauth, cloudflared, dockge]
caddy_private_domains: [pinas.example.com]
cloudflared_ingress:                     # the app joins the `services` Docker network
  - hostname: app.example.com
    service: "http://myapp:8080"
drives:
  - { uuid: "1111-AAAA", mount: /mnt/data, roles: [fast, primary] }
```

<details>
<summary>What runs on every host (the base role)</summary>

- Base packages, Docker Engine with Compose, `timezone`, and sleep and hibernate masked.
- `ssh_authorized_keys` and passwordless sudo for the Ansible user. A key you delete from the setting stays on the host
  until you remove it from `~/.ssh/authorized_keys`.
- `docker_data_root`, container log rotation, the shared Docker networks, `alert.sh`.
- The system log kept on disk, so a frozen host leaves a record in `journalctl -b -1` (`journal_storage: volatile` keeps it in RAM).
- Terminal tools (`terminal_tools_enabled: false` skips them): Ghostty terminfo, zellij, and zoxide, bat and eza in
  interactive bash only. `sdu <folder>` shows what fills a drive (gdu, look-only).

</details>

## A second laptop

`config/` is not in git; `just sync` copies it between laptops through the hosts
([Secrets and syncing config](./operate.md#secrets-and-syncing-config)).

1. Clone the repo, install the tools ([You need](#you-need)), run `just deps`.
2. Get `config/`, one of two ways:
   - **`config/` in git** ([how](./operate.md#secrets-and-syncing-config)): `git clone <config repo URL> config`.
   - **Otherwise:** copy `config/inventory.yml` from the first laptop, then `just sync pull` fetches the rest.
3. Put the vault password from your password manager in `config/.vault-pass` (`chmod 600`); git and the sync both leave it out.

## Move a host to new hardware

The old host keeps running until the new one works.

1. Add the new host under a new name and copy the whole `config/host_vars/<old>/` folder, `vault.yml` included. Do not run
   `just setup` for it: its new random database passwords would not match the data you restore.
2. Plug in the data drives, one at a time, or restore onto new ones ([restore](./backups.md#restore-files)).
3. Deploy the new host (steps 3 to 6) and check each stack.
4. Move public names last: a hostname may be in only one host's `cloudflared_ingress`. Take it out of the old host, deploy both.
5. Retire the old host: `just remove <old> <stack>` for each stack, `just sync wipe <old>`, then take it out of `config/inventory.yml`.

## Memory limits

Raspberry Pi firmware starts the kernel with the memory cgroup off, so Docker ignores a container's memory limit and one
container can take all the RAM. With `pi_enabled: auto` (the default) the deploy adds `cgroup_enable=memory cgroup_memory=1`
to `pi_cmdline_file` on a Pi; other hosts are skipped.

1. Deploy, reboot, unlock if needed.
2. Recreate each container with a memory limit: one created while the cgroup was off stored none.

   ```bash
   just deploy immich --limit pinas -e docker_recreate=always   # -e: a setting for this run only
   ```

- **Check:** `memory` is in `cat /sys/fs/cgroup/cgroup.controllers`, and `docker inspect <container> --format '{{.HostConfig.Memory}}'` is not `0`.
- **Size a limit to the app's peak**, not its average: below it the app is killed. `immich_machine_learning_memory_limit`
  caps Immich's machine learning, the usual cause of load after a photo import.
- **Off:** `pi_enabled: false`, deploy, reboot. The two arguments come out, also if you added them by hand.
- **A Pi that does not boot** after a change: the old file is kept as `cmdline.txt.bak`. Put the root drive in another
  machine and copy it over `cmdline.txt` in the boot partition.
- **Short of RAM:** load far above the core count, stalling SSH, kills in `journalctl -k | grep -i "out of memory"`.

## Swap

zram is swap kept compressed in RAM: fast, no disk wear, but it costs some RAM. Use it when `free -m` shows swap in use
under normal load; it delays kills, but does not help when the working set is larger than RAM.

- **On:** `zram_enabled: true`, deploy, reboot. `zram_ram_fraction` sets its size as a fraction of RAM.
- **Off:** `zram_enabled: false`, deploy, reboot.
- **Check:** `zramctl` shows its size, the data held and its compressed size (`COMPR`).

<details>
<summary>Which tool, writeback</summary>

- Raspberry Pi OS sizes zram with `rpi-swap`; other hosts get `systemd-zram-generator`.
- On Raspberry Pi OS, `zram_writeback_enabled` (default on) lets `rpi-swap` move idle pages to a file on the root drive, a
  few writes a day. `false` keeps all in RAM.

</details>

## Connectivity watchdog

A host can keep a Wi-Fi address and answer ping while every TCP connection fails, and drop off Tailscale unnoticed.
`connectivity_watchdog_enabled: true` checks every 2 minutes from root's cron:

- It tries TCP port 443 on each of `connectivity_probe_addresses`; one answer means online.
- After 3 failures in a row it runs `nmcli connection down` and `up` on the connection with the default route, at most
  every 30 minutes and 6 times per outage, and never reboots. Without NetworkManager it only logs. The numbers are
  settings in `roles/connectivity_watchdog/defaults/main.yml`.
- Each step is in `journalctl -t connectivity`. Back online, it sends one alert as sender `system` ([Alerts](./operate.md#alerts)).

## Wi-Fi power saving

Wi-Fi power saving can stall a busy host. `wifi_powersave_off_enabled: true` turns it off for every NetworkManager Wi-Fi
profile from its next connect (unless the profile sets `powersave` itself). To apply it now, over another link:

```bash
sudo nmcli connection down "<wifi profile>"   # nmcli con show lists the profiles
sudo nmcli connection up "<wifi profile>"
```

## Direct Ethernet link

A cable from the host's idle Ethernet port to a laptop, for fast copies and a way in when Wi-Fi is down. The host is
`10.10.20.1`; the laptop gets `10.10.20.2` from a dnsmasq on that port only. No gateway, so no internet over it.

1. `direct_link_enabled: true`, and on a non-Pi host `direct_link_iface` (`ip link` lists ports). The address settings
   are in `roles/base/defaults/main.yml`.
2. `just deploy base --limit pinas`. It refuses the port that carries the host's default route.
3. Plug in the cable. Copyparty is at `http://10.10.20.1:3923`.

Every host is `10.10.20.1`: give each its own `HostKeyAlias` in `~/.ssh/config`, or SSH reports a changed key.

## Tailscale exit node

`tailscale_exit_node: true` lets other tailnet devices send all their traffic through the host: the deploy turns on packet
forwarding and advertises it. A host that has not run `tailscale up` is skipped, so deploy `tailscale` again after
joining. Approve the node once in the Tailscale admin console (Machines, the host, Edit route settings). `false` stops
advertising it.
