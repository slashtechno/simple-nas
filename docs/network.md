# Network

How you and Ansible reach a host: its LAN address, its tailnet name, or a cable. Switch: `tailscale_enabled`, `direct_link_enabled`, `wifi_powersave_off_enabled`, `connectivity_watchdog_enabled`. Settings: `just settings tailscale`, `just settings direct_link`, `just settings connectivity`. Needs: a Tailscale account for the tailnet; NetworkManager on the host for the Wi-Fi setting and for the watchdog to reconnect.

## How it works

Every deploy and every `just` command that touches a host is SSH to the `ansible_host` of its entry in `config/inventory.yml`. A new host starts with its LAN address there. Once it has joined the tailnet, its tailnet name replaces it and works from any network. The `tailscale` role installs Tailscale with Tailscale's own install script and never logs it in: no key for your tailnet is in the repo or the vault.

The host picks its network through NetworkManager:

- `autoconnect-priority` chooses among the saved networks in range. Nothing tests for internet: with the ISP down, the host stays on home Wi-Fi.
- An active profile is not replaced, so a host on a hotspot stays there when home Wi-Fi returns, until you switch it back with `nmcli con up`.
- The direct link is a static profile with no gateway: it is up whenever the cable is in, beside Wi-Fi. Each host has its own address in one network, so a cable or switch can join any of them, and Tailscale between two of them takes the cable by itself.
- The watchdog tests real TCP connections and, when they fail, reconnects the connection that carries the default route.

## Join the tailnet

1. Deploy the role over the LAN address (on a new host, [setup.md](./setup.md) runs it together with `storage` and `base`):

   ```bash
   just deploy tailscale --limit pinas -K   # -K asks for the sudo password, needed until the base role has run once
   ```

2. Log the host in, and open the link it prints:

   ```bash
   ssh <user>@<LAN address> sudo tailscale up
   ```

3. In `config/inventory.yml`, set the host's `ansible_host` to its tailnet name (`pinas.<tailnet>.ts.net`).
4. In the Tailscale admin console, turn off key expiry for the host. A node key expires after 180 days otherwise, and a headless host then drops off the tailnet.

## Set Tailscale's options

`tailscale_set_args` holds flags for `tailscale set` (`tailscale set --help` lists them), applied at each deploy. An exit node lets other tailnet devices send all their traffic through the host; a subnet route lets them reach a device on the host's home network that has no Tailscale.

1. List the flags in the host's `vars.yml`, each with `=` for a value:

   ```yaml
   tailscale_set_args: [--advertise-exit-node, --advertise-routes=192.168.1.0/24]
   ```

2. Deploy:

   ```bash
   just deploy tailscale --limit pinas
   ```

3. Approve an exit node or routes in the Tailscale admin console (Machines, the host, Edit route settings).

Taking a flag out of the list leaves it as it is: deploy its off form once (`--advertise-exit-node=false`, `--advertise-routes=`), then take that out too. The host keeps forwarding packets, as it does for Docker anyway; to stop it, delete `/etc/sysctl.d/99-tailscale-forwarding.conf` after that, because a deploy with either form in the list writes the file. A host that has not run `tailscale up` is skipped: deploy `tailscale` again after it joins.

## Set up a direct Ethernet link

A cable from the host's idle Ethernet port to a laptop, to another host, or to a switch that joins several: fast copies, and a way in when Wi-Fi is down. The host hands a laptop an address, on that port only.

1. Set `direct_link_enabled: true` in the host's `vars.yml`. On a host that is not a Pi, also set `direct_link_iface` to the port (`ip link` on the host lists them). The deploy refuses the port that carries the default route, a host with neither NetworkManager nor netplan, and an address another host in the same deploy has.
2. Deploy:

   ```bash
   just deploy base --limit pinas
   ```

3. Plug in the cable and connect to the host's name with `.local`:

   ```bash
   ssh <user>@pinas.local
   ```

Each host takes its own address, worked out from its inventory name unless you set `direct_link_ip`, so two hosts on one cable do not clash. The `.local` name is the host's `hostname`, answered on every network the host is on.

Between two hosts that are both on the tailnet, nothing more is needed: Tailscale finds the cable and uses it for the tailnet name, and goes back to Wi-Fi when the cable is out. So a backup or a [Copyparty remote](../ansible/stacks/copyparty/README.md#show-another-servers-folders) set up with tailnet names speeds up when the cable is in.

```bash
tailscale ping <other host>   # on one host, the other's name: "via 10.10.20.x" means the cable carries it
```

Where NetworkManager runs, a changed link setting applies when the cable is next plugged in. To apply it with the cable in, on the host:

```bash
sudo nmcli con up direct-link   # activates the saved profile again; the cable's link drops for a moment
```

## Turn off Wi-Fi power saving

Wi-Fi power saving can stall a busy host. `wifi_powersave_off_enabled: true`, then `just deploy base --limit pinas`, turns it off for every NetworkManager Wi-Fi profile that does not set `powersave` itself. It applies at the profile's next connect. To apply it at once, over another link:

```bash
nmcli con show                                # the profiles
sudo nmcli connection up "<wifi profile>"     # reconnects it: Wi-Fi drops for a moment, so not over Wi-Fi
```

## Turn on the connectivity watchdog

A host can keep its Wi-Fi address and answer ping while every TCP connection fails. Set `connectivity_watchdog_enabled: true` and deploy:

```bash
just deploy connectivity_watchdog --limit pinas
```

Every 2 minutes it tries TCP port 443 on two public addresses; one answer means online. After several failures in a row it reconnects, a bounded number of times per outage (the numbers are at the top of `ansible/roles/connectivity_watchdog/files/connectivity-watchdog.sh`). Back online, it sends one alert ([alerts.md](./alerts.md)).

```bash
journalctl -t connectivity   # on the host: every failed check, and the link's state before each reconnect
```

## Limits

- A deploy that breaks the connection it runs over leaves the host reachable only from its console. Before changing Wi-Fi, the direct link or Wi-Fi power saving, check that a second way in works and run `just preview base --limit pinas`.
- The watchdog never reboots, and without NetworkManager it only logs. It cannot tell an internet outage from a fault on the host.

## If it breaks

### The host is off the network

Try each way in, and stop at the first that works:

1. **The tailnet name.** A host online by any route (home Wi-Fi, a phone hotspot it knows) answers `ssh <user>@pinas.<tailnet>.ts.net` from anywhere.
2. **The LAN address**, from the same network. This is the way in when the host's Tailscale key expired; then run `sudo tailscale up` again.
3. **The direct link**, if it is set up: plug in the cable, `ssh <user>@pinas.local`.
4. **A monitor and keyboard.**

Once logged in:

```bash
nmcli con show                  # saved profiles, and which are active
nmcli device wifi list          # networks the host sees
nmcli con up "<home profile>"   # switch to that profile
journalctl -t connectivity      # what the watchdog saw, if it is on
```

### The `.local` name does not answer on the direct link

Use the address instead, and check that the host's port has it. An address or network size that is not the one you set was [not applied yet](#set-up-a-direct-ethernet-link).

```bash
ip -4 addr show eth0            # on the host: direct_link_ip and direct_link_prefix, once the cable is in (eth0: its direct_link_iface)
systemctl status avahi-daemon   # on the host: the service that answers for the .local name
```

A laptop that got no address from the host shows one starting `169.254`; unplug the cable and plug it in again.

### SSH says the host's key changed

The host was reinstalled, so its key is new. Forget the saved one:

```bash
ssh-keygen -R pinas.example.ts.net   # -R: remove the saved key for this address (the host's ansible_host)
```
