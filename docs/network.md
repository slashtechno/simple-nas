# Network

How you and Ansible reach a host: its LAN address, its tailnet name, or a cable. Switches: `tailscale_enabled` (on), `direct_link_enabled`, `wifi_powersave_off_enabled`, `connectivity_watchdog_enabled` (all off). Settings: `just settings tailscale`, `just settings direct_link`, `just settings connectivity`. Needs: a Tailscale account; NetworkManager on the host for the Wi-Fi setting and for the watchdog to reconnect.

## How it works

```mermaid
flowchart LR
  laptop[Laptop] -->|"LAN address: same network only"| host[Host]
  laptop -->|"tailnet name: from any network"| host
  laptop -->|"direct link: a cable, no router"| host
```

Every deploy and every `just` command that touches a host is SSH to the `ansible_host` of its entry in `config/inventory.yml`. A new host starts with its LAN address there. Once it has joined the tailnet, its tailnet name replaces it and works from anywhere.

The `tailscale` role installs Tailscale and never logs it in: no key for your tailnet is in the repo or the vault. Private web names depend on the tailnet too ([web-access.md](./web-access.md)).

The direct link is a second way in that needs no router, Wi-Fi or internet. The watchdog and the Wi-Fi setting keep a wireless host from dropping off unnoticed.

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

## Use the host as an exit node

Other tailnet devices can send all their traffic through the host.

1. Set `tailscale_exit_node: true` in the host's `vars.yml`.
2. Deploy. The role turns on packet forwarding and advertises the node:

   ```bash
   just deploy tailscale --limit pinas
   ```

3. Approve it once in the Tailscale admin console (Machines, the host, Edit route settings).

`false` stops advertising it. A host that has not run `tailscale up` is skipped: deploy `tailscale` again after it joins.

## Set up a direct Ethernet link

A cable from the host's idle Ethernet port to a laptop: fast copies, and a way in when Wi-Fi is down. The host has a fixed address and hands the laptop one, on that port only, with no gateway.

1. Set `direct_link_enabled: true` in the host's `vars.yml`. On a host that is not a Pi, also set `direct_link_iface` to the port (`ip link` on the host lists them). The deploy refuses the port that carries the default route, and a host with neither NetworkManager nor netplan.
2. Deploy:

   ```bash
   just deploy base --limit pinas
   ```

3. Plug in the cable and connect to the host's `direct_link_ip`:

   ```bash
   ssh <user>@10.10.20.1   # the default direct_link_ip
   ```

Every host has the same address on its link. Give each host its own `HostKeyAlias` in the laptop's `~/.ssh/config`, or SSH reports a changed key when you move the cable.

## Turn off Wi-Fi power saving

Wi-Fi power saving can stall a busy host. `wifi_powersave_off_enabled: true`, then `just deploy base --limit pinas`, turns it off for every NetworkManager Wi-Fi profile that does not set `powersave` itself. It applies at the profile's next connect. To apply it at once, over another link:

```bash
nmcli con show                                # the profiles
sudo nmcli connection down "<wifi profile>"   # drops Wi-Fi: do not run this over Wi-Fi
sudo nmcli connection up "<wifi profile>"
```

## Turn on the connectivity watchdog

A host can keep its Wi-Fi address and answer ping while every TCP connection fails, and so drop off the tailnet with nothing reporting it. Set `connectivity_watchdog_enabled: true` and deploy:

```bash
just deploy connectivity_watchdog --limit pinas
```

Every 2 minutes it tries TCP port 443 on each of `connectivity_probe_addresses`; one answer means online. After `connectivity_failures_before_action` failures in a row it takes the default route's connection down and up again, at most once per `connectivity_cooldown_minutes` and `connectivity_max_reconnects` times per outage. Back online, it sends one alert ([alerts.md](./alerts.md)).

```bash
journalctl -t connectivity   # on the host: every failed check, and the link's state before each reconnect
```

## Change network settings safely

A deploy that breaks the connection it runs over leaves the host reachable only from its console. Before changing Wi-Fi, the direct link or Wi-Fi power saving:

1. Check a second way in works (the tailnet name, the direct link, or a monitor and keyboard).
2. Preview:

   ```bash
   just preview base --limit pinas   # base holds the network settings; changes nothing
   ```

## Limits

- The watchdog never reboots, and without NetworkManager it only logs. It cannot tell an internet outage from a fault on the host, so its reconnects are bounded.
- `tailscale_enabled: false` removes Tailscale's apt source and key only. The package, the login and the connection stay.
- A preview does not show Tailscale's install.
- A deploy never upgrades Tailscale; `just os-upgrade` does ([deploy.md](./deploy.md)).

## If it breaks

### The host is off the network

Neither SSH nor its web names answer. Try each way in, and stop at the first that works:

1. **The tailnet name.** A host online by any route (home Wi-Fi, a phone hotspot it knows) answers `ssh <user>@pinas.<tailnet>.ts.net` from anywhere.
2. **The LAN address**, from the same network. This is the way in when the host's Tailscale key expired; then run `sudo tailscale up` again.
3. **The direct link**, if it is set up: plug in the cable, `ssh <user>@10.10.20.1`.
4. **A monitor and keyboard.**

Once logged in:

```bash
nmcli con show                  # saved profiles, and which are active
nmcli device wifi list          # networks the host sees
nmcli con up "<home profile>"   # switch to that profile
journalctl -t connectivity      # what the watchdog saw, if it is on
```

### SSH says the host's key changed

The host was reinstalled, so its key is new. Forget the saved one:

```bash
ssh-keygen -R pinas.example.ts.net   # -R: remove the saved key for this address (the host's ansible_host)
```

On the direct link the cause is another host at the same address: see `HostKeyAlias` [above](#set-up-a-direct-ethernet-link).

<details>
<summary>How the host picks a network</summary>

- NetworkManager's `autoconnect-priority` chooses among the saved networks in range. It does not check for internet: with home Wi-Fi up and the ISP down, the host stays on home Wi-Fi.
- It does not replace an active profile, so a host on a hotspot stays there when home Wi-Fi returns. Switch it back with `nmcli con up` over the tailnet.
- The direct link is a static profile with no gateway, so it is up whenever the cable is in, beside Wi-Fi.
- cloud-init (Raspberry Pi Imager, Ubuntu) sets up the network at first boot only: the base role tells it to leave the network config alone after that.

</details>
