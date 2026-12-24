# Host

What every host gets before any app runs, and how it handles memory. Switch: the `base` role always runs; `pi_enabled`, `zram_enabled`, `terminal_tools_enabled`. Settings: `just settings ssh`, `just settings journal`, `just settings docker`, `just settings pi_`, `just settings zram`. Needs: a Debian-family OS with SSH, Python and no Docker snap (the deploy checks).

## How it works

The `base` role prepares every host: sudo and your SSH keys for the Ansible user, the timezone, base packages, Docker with its networks and log rotation, the system log, sleep and hibernate masked. Its other parts have their own pages: [network.md](./network.md), [alerts.md](./alerts.md), the disk check in [drive-health.md](./drive-health.md), Docker's storage location in [drives.md](./drives.md).

Memory is handled in four steps, in the order they act:

1. **Limit.** A container that passes its memory limit is killed alone; the rest of the host carries on.
2. **Cgroup.** The kernel's memory cgroup enforces the limit. Raspberry Pi firmware starts the kernel with it off, so on a Pi Docker accepts a limit and ignores it. The `pi` role turns it on (`auto` applies on a Pi, which the role tells from `/proc/device-tree/model`).
3. **Swap.** When RAM runs short, the kernel moves idle memory to swap. The `zram` role makes that swap a compressed part of RAM, on any host.
4. **Kill.** With RAM and swap full, the kernel kills the process that holds the most memory.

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

`volatile` keeps it in RAM and spares the root drive the writes. Deploy `base` to apply either.

## Use the terminal tools

The Ansible user's interactive shell on the host has `sdu <folder>` (what fills a drive, folder by folder: gdu as root, its delete key off), `zellij` (sessions that survive a dropped SSH connection), `cd <word>` (zoxide: jumps to the most-used folder matching the word) and bat and eza as `cat` and `ls` (`\cat` runs the real one). Scripts, timers and `ssh pinas <command>` get the real commands. `terminal_tools_enabled: false` and a deploy of `base` take all of it out.

A host does not know the Ghostty terminal, so full-screen programs misbehave there until it has Ghostty's entry. Ghostty installs that itself at the first `ssh` to a host, with this line in its config on your laptop:

```
shell-integration-features = ssh-env,ssh-terminfo
```

## Enforce memory limits on a Raspberry Pi

With `pi_enabled: auto` a deploy adds `cgroup_enable=memory cgroup_memory=1` to the kernel command line (`pi_cmdline_file`).

1. Deploy, then reboot the host. Unlock its encrypted folders if it has any ([encryption.md](./encryption.md)).

   ```bash
   just deploy pi --limit pinas
   ```

2. Recreate each container that has a limit ([deploy.md](./deploy.md#recreate-containers)):

   ```bash
   just deploy immich --limit pinas -e docker_recreate=always   # -e: a setting for this run only
   ```

3. Check, on the host:

   ```bash
   cat /sys/fs/cgroup/cgroup.controllers                          # lists `memory`
   docker inspect <container> --format '{{.HostConfig.Memory}}'   # the limit in bytes; 0 means none
   ```

`pi_enabled: false`, a deploy and a reboot take the two arguments out again, also if you added them by hand.

## Cap an app's memory

`crafty_memory_limit` and `immich_machine_learning_memory_limit` are the shipped limits. Set one in the host's `vars.yml` and deploy the stack. A stack of your own takes `mem_limit` in its `compose.yml`.

Size a limit to the app's peak, not its average: below the peak the kernel kills the app.

## Add compressed swap

zram costs some RAM. It writes nothing to a drive, except on Raspberry Pi OS, where `zram_writeback_enabled` moves idle pages to the root drive a few times a day. Use it when `free -m` shows swap in use under normal load. It delays kills but does not help when the apps need more than the RAM.

1. Set `zram_enabled: true` in the host's `vars.yml`. `zram_ram_fraction` sizes it.
2. Deploy, then reboot:

   ```bash
   just deploy zram --limit pinas
   ```

3. Check on the host: `zramctl` shows its size, the data held and its compressed size (`COMPR`).

`zram_enabled: false`, a deploy and a reboot return to the OS default.

## Limits

- A log setting in `docker_options` applies to containers created after the change.
- Caddy, Dockge, Dozzle, Glances and Gitea's runner have the Docker socket, and with it control every container, whatever their network; `:ro` on the socket does not limit what they may ask. Tinyauth reads labels through a proxy that allows reading only.
- eza needs Debian 13 or Ubuntu 24.04; an older host keeps the real `ls`. zellij is installed on arm64 and x64 only.

## If it breaks

### Memory is running out

Load far above the core count, or SSH that stalls. Check on the host:

```bash
free -m                                        # RAM and swap in use
journalctl -k | grep -i "out of memory"        # kills since boot (-b -1: the previous boot)
docker info 2>&1 | grep -i "memory limit"      # "No memory limit support": limits are not enforced
```

Then take a stack out of `stacks`, [cap one](#cap-an-apps-memory), [enforce the limits](#enforce-memory-limits-on-a-raspberry-pi) or [add swap](#add-compressed-swap).

### A Pi does not boot after a deploy changed its command line

The deploy keeps the old file beside the new one, as `cmdline.txt.bak`. Put the root drive in another machine and copy it over `cmdline.txt` in the boot partition.
