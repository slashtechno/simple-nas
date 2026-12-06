# Host

What every host gets before any app runs, and the memory settings. Switches: the `base` role always runs; `pi_enabled` (`auto`), `zram_enabled` (off), `terminal_tools_enabled` (on). Settings: `just settings ssh`, `just settings journal`, `just settings docker`, `just settings pi_`, `just settings zram`. Needs: a Debian-family OS with SSH, Python and no Docker snap (the deploy checks).

## How it works

Three roles set up the machine itself:

| Role | What it does |
|---|---|
| `base` | Passwordless sudo for the Ansible user, your SSH keys, the timezone, base packages (git, vim, jq, curl), Docker Engine with Compose, container log rotation, the Docker networks ([web-access.md](./web-access.md)), the system log kept on disk, sleep and hibernate masked, the terminal tools, `alert.sh` ([alerts.md](./alerts.md)) and the daily disk check ([drive-health.md](./drive-health.md)). Its network settings are in [network.md](./network.md), Docker's storage location in [drives.md](./drives.md). |
| `pi` | Raspberry Pi-only tweaks. `auto` applies them on a Pi, which the role tells from `/proc/device-tree/model`; other hosts are left alone. Its one tweak is the memory cgroup. |
| `zram` | Compressed swap in RAM, on any host. |

A container's memory limit is enforced by the kernel's memory cgroup. Raspberry Pi firmware starts the kernel with it off, so on a Pi Docker accepts a limit and ignores it, and one container can take all the RAM. The `pi` role turns it on.

## Add an SSH key

1. Add the public key to `ssh_authorized_keys` in `config/group_vars/all/vars.yml`, one line per device.
2. Deploy from a laptop whose key the hosts already have:

   ```bash
   just deploy base
   ```

Keys are added, never removed. To take one away, delete it from the setting and from `~/.ssh/authorized_keys` on each host.

## Choose where the system log is kept

`journal_storage: persistent` keeps the log on the root drive, so a host that froze or reset leaves a record:

```bash
journalctl -b -1   # on the host: the log of the previous boot
```

`volatile` keeps it in RAM and spares the root drive the writes; the log is gone after a reboot. Deploy `base` to apply either.

## Use the terminal tools

In the Ansible user's interactive shell on the host:

| Command | What it is |
|---|---|
| `sdu <folder>` | What fills a drive, folder by folder (gdu, as root, with its delete key off) |
| `zellij` | Terminal sessions that survive a dropped SSH connection |
| `cd <word>` | Jumps to the most-used folder matching the word (zoxide); paths work as before |
| `cat`, `ls` | bat and eza: the same, with colours (`\cat` runs the real one) |

Scripts, cron and `ssh pinas <command>` get the real commands. The Ghostty terminfo entry comes too: without it, full-screen programs misbehave over SSH from Ghostty. `terminal_tools_enabled: false` and a deploy of `base` take all of it out.

## Enforce memory limits on a Raspberry Pi

With `pi_enabled: auto` a deploy adds `cgroup_enable=memory cgroup_memory=1` to the kernel command line (`pi_cmdline_file`).

1. Deploy, then reboot the host. Unlock its encrypted folders if it has any ([encryption.md](./encryption.md)).

   ```bash
   just deploy pi --limit pinas
   ```

2. Recreate each container that has a limit. One created while the cgroup was off stored none:

   ```bash
   just deploy immich --limit pinas -e docker_recreate=always   # -e: a setting for this run only
   ```

3. Check, on the host:

   ```bash
   cat /sys/fs/cgroup/cgroup.controllers                               # lists `memory`
   docker inspect <container> --format '{{.HostConfig.Memory}}'        # the limit in bytes; 0 means none
   ```

`pi_enabled: false`, a deploy and a reboot take the two arguments out again, also if you added them by hand.

## Cap an app's memory

`crafty_memory_limit` and `immich_machine_learning_memory_limit` are the shipped limits; Immich's machine learning is the usual cause of load after a photo import. Set one in the host's `vars.yml` and deploy the stack. A stack of your own takes `mem_limit` in its `compose.yml`.

Size a limit to the app's peak, not its average: below the peak the kernel kills the app.

## Add compressed swap

zram is swap kept compressed in RAM: fast, no drive wear, at the cost of some RAM. Use it when `free -m` shows swap in use under normal load. It delays kills but does not help when the apps need more than the RAM.

1. Set `zram_enabled: true` in the host's `vars.yml`. `zram_ram_fraction` sizes it.
2. Deploy, then reboot:

   ```bash
   just deploy zram --limit pinas
   ```

3. Check on the host: `zramctl` shows its size, the data held and its compressed size (`COMPR`).

`zram_enabled: false`, a deploy and a reboot return to the OS default.

## Limits

- A deploy never upgrades OS packages or Docker: [deploy.md](./deploy.md).
- `docker_log_opts` applies to containers created after the change.
- eza needs Debian 13 or Ubuntu 24.04; an older host keeps the real `ls`. zellij is installed on arm64 and x64 only.

## If it breaks

### Memory is running out

Load far above the core count, SSH that stalls, or kills in the kernel log. Check on the host:

| Command | Shows |
|---|---|
| `free -m` | RAM and swap in use |
| `journalctl -k \| grep -i "out of memory"` | Kills since boot (`-b -1` for the previous boot) |
| `docker info 2>&1 \| grep -i "memory limit"` | `No memory limit support`: limits are not enforced ([above](#enforce-memory-limits-on-a-raspberry-pi)) |
| `docker inspect <container> --format '{{.HostConfig.Memory}}'` | `0`: that container has no limit |
| `zramctl` | zram's size and how full it is |

Then take a stack out of `stacks`, [cap one](#cap-an-apps-memory), or [add swap](#add-compressed-swap).

### A Pi does not boot after a deploy changed its command line

The deploy keeps the old file beside the new one, as `cmdline.txt.bak`. Put the root drive in another machine and copy it over `cmdline.txt` in the boot partition.

<details>
<summary>Which tool makes the zram device</summary>

Raspberry Pi OS sizes zram through `rpi-swap`; other hosts get `systemd-zram-generator`. On Raspberry Pi OS, `zram_writeback_enabled` lets `rpi-swap` move idle pages to a file on the root drive, a few writes a day; `false` keeps everything in RAM. Other hosts have no writeback.

</details>
