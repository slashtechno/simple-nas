# Host

What a deploy sets up on every server besides the apps: SSH keys, Docker, logs, terminal tools and memory. The `base` part always runs. Switches for the rest: `terminal_tools_enabled`, `pi_enabled` and `zram_enabled`. Settings: `just settings docker`, `just settings zram`. Needs: a Debian-family OS with SSH and Python.

## How it works

The `base` role prepares the server. It adds your SSH keys, sets the timezone, installs Docker, keeps the system log across reboots, and stops the machine from going to sleep.

Two more roles deal with memory, because a small server can run out of it:

- **`pi`** makes memory limits work on a Raspberry Pi. With a limit, an app that uses too much is killed on its own. Without one, it can slow down the whole server until the kernel kills something.
- **`zram`** adds swap that is a compressed part of the RAM, so more fits before anything has to be killed.

## Add an SSH key

1. Add the public key to `ssh_authorized_keys` in `config/group_vars/all/vars.yml`, one line per device.
2. Deploy from a laptop that can already log in:

   ```bash
   just deploy base
   ```

A deploy only adds keys. To remove one, for example of a laptop you lost, delete it from the setting and from `~/.ssh/authorized_keys` on each server. Before you log out, check in a second terminal that you can still log in.

## Read the log of the previous boot

If a server froze or restarted by itself, look at what it logged before that:

```bash
journalctl -b -1   # on the server: the log of the previous boot
```

## Use the terminal tools

When you log in over SSH, these are ready to use:

- `sdu /mnt/data` shows what fills a drive, folder by folder. It can't delete anything.
- `zellij` keeps your terminal session running when the connection drops.
- `cd photos` jumps to the folder you use most with that word in its path.
- `cat` and `ls` are replaced by `bat` and `eza`, which add colours. `\cat` runs the original.

Scripts still get the original commands. To remove the tools, set `terminal_tools_enabled: false` and deploy `base`.

If you use the Ghostty terminal, full-screen programs may look wrong on the server. Add this line to Ghostty's config on your laptop:

```
shell-integration-features = ssh-env,ssh-terminfo
```

## Enforce memory limits on a Raspberry Pi

A Raspberry Pi starts with memory limits turned off in the kernel, and Docker then ignores them. A deploy turns them on by adding `cgroup_enable=memory cgroup_memory=1` to `/boot/firmware/cmdline.txt`. That takes effect after a reboot:

1. Deploy, reboot the server, and [unlock](./encryption.md#unlock-after-a-boot) its encrypted folders if it has any.

   ```bash
   just deploy pi --limit pinas
   ```

2. Recreate the containers, because those made before the reboot have no limit ([why](./deploy.md#recreate-containers)):

   ```bash
   just deploy '' --limit pinas -e docker_recreate=always
   ```

3. Check it on the server:

   ```bash
   cat /sys/fs/cgroup/cgroup.controllers                          # should list `memory`
   docker inspect <container> --format '{{.HostConfig.Memory}}'   # the limit in bytes; 0 means none
   ```

To undo it, set `pi_enabled: false`, deploy and reboot. On any other machine the setting does nothing.

## Cap an app's memory

Write `mem_limit` under a service in the app's `compose.yml`, such as `mem_limit: 3g`. To set it on one server only, use `compose.<host>.yml` ([apps.md](./apps.md#change-a-shipped-stack)). On a small server, Immich's `immich_machine_learning` is the one to limit first.

Choose a limit above the most the app ever uses, because the app is killed when it reaches the limit.

## Add compressed swap

Turn this on if `free -m` shows swap in use during normal work. It helps a server that is a little short of memory. It doesn't help if the apps need much more than there is.

1. Set `zram_enabled: true` in the server's `vars.yml`. `zram_ram_fraction` sets its size.
2. Deploy, then reboot:

   ```bash
   just deploy zram --limit pinas
   ```

3. Run `zramctl` on the server to see its size and how much it holds.

To undo it, set `zram_enabled: false`, deploy and reboot.

## Limits

- Caddy, Dockge, Dozzle, Glances and Gitea's runner can use Docker's socket. Anyone who takes over one of them controls every container on the server.
- A change to the log settings in `docker_options` applies only to containers created after it.
- `eza` needs Debian 13 or Ubuntu 24.04. An older server keeps the original `ls`.

## If it breaks

### Memory is running out

The server is very slow, SSH stalls, or apps are killed. Check on the server:

```bash
free -m                                        # RAM and swap in use
journalctl -k | grep -i "out of memory"        # what was killed since the boot (-b -1: in the previous boot)
docker info 2>&1 | grep -i "memory limit"      # "No memory limit support": limits don't work
```

Then take an app out of `stacks`, [limit one](#cap-an-apps-memory), [make limits work on a Raspberry Pi](#enforce-memory-limits-on-a-raspberry-pi) or [add swap](#add-compressed-swap).

### A Pi does not boot after a deploy changed its command line

The deploy changes one file that the Pi needs to start, and keeps the original beside it as `cmdline.txt.bak`.

1. Put the Pi's root drive in another computer and open its boot partition, the small one that has `cmdline.txt` in it.
2. Copy `cmdline.txt.bak` over `cmdline.txt`, put the drive back and start the Pi.
3. If it starts, set `pi_enabled: false` in the server's `vars.yml` before you deploy again. Otherwise the deploy makes the same change again.
