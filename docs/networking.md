# Networking

Manage wifi profiles on the host with `nmcli`, not Ansible. Ansible sets up the shared Docker network and three optional parts: a connectivity watchdog, Wi-Fi power saving off and a direct Ethernet link. HTTPS names and ports for the web apps are in [caddy-reference.md](./caddy-reference.md#web-addresses-and-https).

| I want to | Go to |
|---|---|
| Reach a host that dropped off the network | [If a host drops off the network](#if-a-host-drops-off-the-network) |
| Reconnect automatically when TCP stops working | [Connectivity watchdog](#connectivity-watchdog) |
| Stop the Wi-Fi stalling under load | [Wi-Fi power saving](#wi-fi-power-saving) |
| Copy big files over a cable | [Direct Ethernet link](#direct-ethernet-link) |
| Change network settings safely | [Rules for changing network config](#rules-for-changing-network-config) |

## If a host drops off the network

Work down the list. Stop when you can reach it.

1. **Tailscale.** If the host is online by any route (home wifi, a phone hotspot), `ssh user@<tailnet name>` reaches it from anywhere ([tailnet name](./glossary.md#names-logins-and-the-web)). Disable key expiry for each server in the Tailscale admin console, or an expired node key (180 days) locks a headless host out.
2. **Direct Ethernet link**, if enabled: a cable between your laptop and the host. See [Direct Ethernet link](#direct-ethernet-link).
3. **Local console:** monitor and keyboard.

Once logged in:

```bash
nmcli con show                 # saved profiles, and which are active
nmcli con up "<home profile>"  # switch to home wifi
nmcli device wifi list         # networks the host can see right now
```

## Rules for changing network config

- Do not change the connection Ansible is using without a way back in (Tailscale or Ethernet).
- Run `just preview network --limit <host>` first.

<details>
<summary>How the host picks a network</summary>

- NetworkManager's `autoconnect-priority` chooses among saved networks that are in range. It does not check for internet: with home wifi up and the ISP down, the host stays on home wifi.
- Autoconnect does not replace an already active profile, so a host on a hotspot stays there when home wifi returns. Run `nmcli con up "<home profile>"` over Tailscale.
- There is no switch-back automation. To add one, use a NetworkManager dispatcher script (`/etc/NetworkManager/dispatcher.d/`) or a systemd timer running `nmcli`.
- The direct Ethernet link is a static profile with no gateway, so it is up whenever the cable is in, alongside wifi.

</details>

<details>
<summary>What <code>roles/network</code> does</summary>

- Creates the shared Docker network `docker_network` (`services`) on every host.
- If `/etc/cloud/cloud.cfg.d` exists, tells cloud-init (which configures Raspberry Pi Imager and Ubuntu images at first boot) not to rewrite the network config later.
- Sets up the direct Ethernet link and Wi-Fi power saving when their flags are true.
- Does not edit `/etc/netplan/90-NM-*.yaml`, which NetworkManager generates.
- The direct link uses whichever network stack the host runs; a host with neither stops with a message:

  | Host | The link is | Notes |
  |---|---|---|
  | NetworkManager (Raspberry Pi OS, Ubuntu Desktop) | an `nmcli` profile `direct-link` | wins over the installer's profile by priority |
  | netplan (Ubuntu Server) | `/etc/netplan/60-direct-link.yaml` | overrides the installer's DHCP for the port |

</details>

## Connectivity watchdog

A host can stay on wifi with a valid address and working ping while every TCP connection and DNS lookup fails, and drop off Tailscale unnoticed. `connectivity_watchdog_enabled: true` (default off) runs `connectivity-watchdog.sh` from root's `cron` every 2 minutes:

- It tries TCP port 443 on each address in `connectivity_probe_addresses`; the host is online if any connects. Tuning is in `roles/connectivity_watchdog/defaults/main.yml`.
- After 3 failed checks in a row it runs `nmcli connection down` and `up` on the connection with the default route (never the direct link). It waits 30 minutes between reconnects, stops after 6 per outage and never reboots. A host without NetworkManager only logs.
- Every step is in the system log (`journalctl -t connectivity`), with a snapshot of the link taken before each reconnect, because the fault is gone after one. When the check works again, one alert goes through `alert.sh` ([ntfy](./services.md#ntfy-failure-alerts)).
- To inspect a live fault, `sudo apt install tcpdump iw` first (the deploy does not).

Deploy it with `just deploy connectivity_watchdog --limit <host>` (`just deploy common` first if alerts are new). Setting the flag to false removes it on the next deploy.

## Wi-Fi power saving

NetworkManager leaves the Wi-Fi radio's power saving on, which can stall a host that serves traffic all day. `wifi_powersave_off_enabled: true` (default off) turns it off for every Wi-Fi profile, from the next time the Wi-Fi connects. To apply it now, over another link (such as the direct Ethernet link):

```bash
sudo nmcli connection down "<wifi profile>"   # not the connection you are logged in over
sudo nmcli connection up "<wifi profile>"
```

A profile that sets `powersave` itself keeps its own value. The deploy stops on a host without NetworkManager, and removes the setting when the flag goes back to false.

## Direct Ethernet link

Cable the host's idle Ethernet port straight to a laptop for fast transfers (about 117 MB/s, against about 4.3 MB/s over Tailscale on wifi). The host is `10.10.20.1` and the laptop gets `10.10.20.2` from a `dnsmasq` scoped to that port. The deploy refuses if the port carries the host's default route.

1. Set `direct_link_enabled: true` in `host_vars/<host>/vars.yml`. The address settings are in `ansible/group_vars/all/defaults-direct-link.yml`. Then `just deploy network --limit <host>`.
2. Plug the cable into the host and the laptop. The laptop picks up its address automatically.
3. Open `https://10.10.20.1:3923` for Copyparty (the default `direct_link_ip` and `copyparty_port`). The certificate is self-signed, so the browser warns once; `http://` on that port works too.

The link has no route to the internet (DHCP only, no DNS or gateway), and `10.10.20.0/30` avoids common VPN and router ranges. Every host answers at `10.10.20.1`, so give each its own `HostKeyAlias` in `~/.ssh/config`, or SSH reports a changed host key when you swap cables.
