#!/bin/bash
# Run every 2 minutes as root by connectivity-watchdog.timer (roles/connectivity_watchdog). A connected network port can have a valid
# address and answer ping while TCP stops working. Nothing reports that, so this checks it: connect to port 443 on
# a few IP addresses. After several failures in a row it reconnects the connection that carries the default
# route, a bounded number of times per outage. It never reboots. When the check works again
# after an outage it sends one alert. Every step is in the system log: journalctl -t connectivity
PATH=/usr/sbin:/usr/bin:/sbin:/bin
here=$(dirname "$(readlink -f "$0")")

# Tried on TCP port 443; the host counts as online when any one connects. Raw IPs, so a DNS fault cannot make a working
# connection look dead.
probe_addresses=(1.1.1.1 8.8.8.8)
# Failed checks in a row (one every 2 minutes) before the connection is reconnected.
failures_before_action=3
# Minutes to wait after a reconnect before trying another.
cooldown_minutes=30
# Reconnects to try in one outage before giving up until a check succeeds again. A real internet outage looks the same as the
# fault on the host, so the watchdog bounds what it does instead of telling them apart.
max_reconnects=6

# Counters live in /run, which is empty after a reboot.
state=/run/connectivity-watchdog
mkdir -p "$state"
fails=$(cat "$state/fails" 2>/dev/null || echo 0)
reconnects=$(cat "$state/reconnects" 2>/dev/null || echo 0)
last_reconnect=$(cat "$state/last_reconnect" 2>/dev/null || echo 0)

online=false
for address in "${probe_addresses[@]}"; do
  if timeout 5 bash -c 'exec 3<>/dev/tcp/$0/443' "$address" 2>/dev/null; then
    online=true
    break
  fi
done

if $online; then
  if [ "$fails" -ge "$failures_before_action" ]; then
    "$here/alert.sh" system connectivity "connectivity restored" "Back online after $fails failed checks and $reconnects reconnects."
  fi
  rm -rf "$state"
  exit 0
fi

fails=$((fails + 1))
echo "$fails" > "$state/fails"
logger -t connectivity "No TCP connection to any probe address (check $fails in a row)"
[ "$fails" -ge "$failures_before_action" ] || exit 0

now=$(date +%s)
if [ "$reconnects" -ge "$max_reconnects" ] || [ $((now - last_reconnect)) -lt $((cooldown_minutes * 60)) ]; then
  exit 0
fi

# Hosts without NetworkManager only log.
if ! command -v nmcli > /dev/null; then
  logger -t connectivity "NetworkManager is not installed, so there is nothing to reconnect"
  exit 0
fi
interface=$(ip route show default | awk '{for (i = 1; i < NF; i++) if ($i == "dev") {print $(i + 1); exit}}')
connection=
[ -z "$interface" ] || connection=$(nmcli --get-values GENERAL.CONNECTION device show "$interface" 2>/dev/null)
if [ -z "$interface" ] || [ -z "$connection" ]; then
  logger -t connectivity "No NetworkManager connection carries the default route, so there is nothing to reconnect"
  exit 0
fi

# The fault is gone once the connection is reset, so write down what it looks like first: packet errors, the
# gateway's ARP entry, which access point and signal wifi uses, and the host's TCP failure counters.
gateway=$(ip route show default dev "$interface" | awk '{print $3; exit}')
{
  echo "State before reconnecting $connection on $interface:"
  ip -s link show dev "$interface"
  ip neigh show to "$gateway" dev "$interface"
  nmcli -f IN-USE,BSSID,CHAN,SIGNAL,RATE device wifi list ifname "$interface" 2> /dev/null
  nstat -az TcpAttemptFails TcpRetransSegs TcpExtTCPTimeouts
} 2>&1 | logger -t connectivity

echo "$((reconnects + 1))" > "$state/reconnects"
echo "$now" > "$state/last_reconnect"
logger -t connectivity "Reconnecting $connection on $interface"
# One `up` on the active profile takes it down and up again. Not `down` then `up`: a profile taken down by nmcli is
# blocked from connecting by itself until a reboot (man nmcli), so a failed `up` would leave the host offline for good.
nmcli connection up "$connection" || logger -t connectivity "Could not reconnect $connection; NetworkManager keeps retrying it"
