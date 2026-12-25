# Network

How your laptop reaches a server: over the home network, over Tailscale, or through a cable. Tailscale is on by default (`tailscale_enabled`) and needs a Tailscale account. The other parts of this page are optional. `just settings tailscale`, `just settings direct_link` and `just settings connectivity` list the settings.

## How it works

```mermaid
flowchart LR
  laptop[Laptop] -->|"Tailscale: pinas.your-tailnet.ts.net, from anywhere"| server[Server]
  laptop -->|"home network: its LAN address"| server
  laptop -->|"direct cable: pinas.local"| server
```

Every deploy, and every `just` command that talks to a server, uses SSH. The address comes from `ansible_host` in `config/inventory.yml`.

A new server starts with its LAN address there. Once it has joined your Tailscale network, called a tailnet, you replace that with its tailnet name, which works from any network.

## Join the tailnet

1. Install Tailscale on the server, while `ansible_host` is still the LAN address. On a new server, [setup.md](./setup.md#5-prepare-the-host) does this together with other parts:

   ```bash
   just deploy tailscale --limit pinas -K   # -K: ask for the sudo password, needed until the base role has run once
   ```

2. Log the server in, and open the link this prints:

   ```bash
   ssh <user>@<LAN address> sudo tailscale up
   ```

3. In `config/inventory.yml`, set `ansible_host` to the tailnet name, `pinas.<tailnet>.ts.net`.
4. In the Tailscale admin console, turn off key expiry for the server. Otherwise it drops off the tailnet after 180 days, until you log it in again.

`<user>` on this page is the server's `ansible_user` from `config/inventory.yml`.

If you don't want Tailscale, set `tailscale_enabled: false` and keep the LAN address in `ansible_host`. Deploys then work only from your home network, and the apps open only at their ports, because [private names](./web-access.md#give-the-host-a-private-domain) need the tailnet.

## Set Tailscale's options

`tailscale_set_args` holds options for the command `tailscale set`. For example, this makes the server an exit node, which your other devices can send all their traffic through, and gives them access to the rest of your home network:

```yaml
tailscale_set_args: [--advertise-exit-node, --advertise-routes=192.168.1.0/24]
```

Deploy `tailscale`, then approve both in the Tailscale admin console, under Machines → the server → Edit route settings. The options are skipped on a server that has not joined the tailnet yet.

Removing an option from the list does not undo it. Deploy its opposite once, such as `--advertise-exit-node=false` or `--advertise-routes=`, and then remove that.

## Set up a direct Ethernet link

You can connect a laptop to the server's unused Ethernet port for faster copies, and as a way in when Wi-Fi is down. The laptop gets its address from the server. A cable or switch between several servers works too.

1. Set `direct_link_enabled: true` in the server's `vars.yml`. If the server is not a Raspberry Pi, also set `direct_link_iface` to the name of the port, which `ip link` on the server shows. The port can't be the one that connects the server to your network, and the deploy stops if it is.
2. Deploy:

   ```bash
   just deploy base --limit pinas
   ```

3. Plug in the cable and connect:

   ```bash
   ssh <user>@pinas.local   # the server's own hostname, with .local
   ```

Two servers that are both on the tailnet find the cable by themselves. Anything that uses their tailnet names, such as a [Copyparty remote](../ansible/stacks/copyparty/README.md#show-another-servers-folders), then goes over the cable, and back over Wi-Fi when you unplug it. To check, run this on one of them:

```bash
tailscale ping <other server>   # "via 10.10.20.x" means it uses the cable
```

If you change a link setting later, unplug the cable and plug it in again after the deploy.

## Turn off Wi-Fi power saving

Wi-Fi power saving can make a busy server stall. To turn it off, set `wifi_powersave_off_enabled: true` and deploy `base`. The server needs to use NetworkManager. The change takes effect the next time Wi-Fi connects, such as after a reboot.

## Turn on the connectivity watchdog

Sometimes a server keeps its Wi-Fi address and answers ping, while every real connection fails. The watchdog notices this and reconnects the network. It needs NetworkManager to do that.

Set `connectivity_watchdog_enabled: true` and deploy:

```bash
just deploy connectivity_watchdog --limit pinas
```

It tests the internet connection every 2 minutes and reconnects after several failures in a row. It can't tell a fault on the server from an internet outage, so it stops trying after a few reconnects. It never reboots the server. When the connection is back, it sends an [alert](./alerts.md).

The number of attempts and the time between them are at the top of `ansible/roles/connectivity_watchdog/files/connectivity-watchdog.sh`. To see what it did, run `journalctl -t connectivity` on the server.

## Limits

A deploy can break the connection it runs over, and then only a monitor and keyboard will get you in. Before you change the direct link or a Wi-Fi setting, check that you have a second way in, and run `just preview base --limit pinas`.

## If it breaks

### The host is off the network

Try these in order:

1. **The tailnet name:** `ssh <user>@pinas.<tailnet>.ts.net`. This works from anywhere, as long as the server is online.
2. **The LAN address,** from your home network: `ssh <user>@<LAN address>`. Your router's list of devices shows it. If this works and the tailnet name doesn't, the server's Tailscale key may have expired. Run `sudo tailscale up` on it, and open the link if it prints one. Then turn off key expiry ([step 4](#join-the-tailnet)).
3. **The direct link,** if you set it up: plug in the cable and run `ssh <user>@pinas.local`.
4. **A monitor and keyboard,** plugged into the server.

Once you are in, look at the network. `nmcli` is there only if the server uses NetworkManager, as Raspberry Pi OS does:

```bash
nmcli con show                       # the saved networks, and which are active
nmcli device wifi list               # the Wi-Fi networks the server can see
sudo nmcli con up "<home network>"   # switch to that one; an SSH session over the old network ends here
journalctl -t connectivity           # what the watchdog saw, if it is on
```

A server that moved to another saved network, such as your phone's hotspot, stays there when the home network returns. The third command switches it back.

If you need `just deploy` or `just unlock` before the tailnet name works again, set `ansible_host` in `config/inventory.yml` to the address that does work. Put the tailnet name back afterwards.

### The `.local` name does not answer on the direct link

On the server, check that the port has its address and that the service behind `.local` names is running:

```bash
ip -4 addr show eth0            # eth0: the port in direct_link_iface
systemctl status avahi-daemon
```

If the port shows an address, use that in place of the name. If it is not the one you set in `direct_link_ip`, or the laptop's own address starts with `169.254`, unplug the cable and plug it in again.

### SSH says the host's key changed

This is expected after you reinstall a server. Remove the old key from the laptop:

```bash
ssh-keygen -R pinas.<tailnet>.ts.net   # the server's ansible_host
```

If you did not reinstall it, find out why the key changed before you connect.
