# Homebridge

HomeKit for devices Apple does not support ([Homebridge](https://homebridge.io)), at `http://<host>:8581`. It uses the host's network, which HomeKit discovery needs, so Caddy and a Cloudflare tunnel cannot reach it.

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on).
2. Open `http://<host>:8581` (plain HTTP), sign in with `admin`/`admin` and change the password at once.
3. Set the HomeKit PIN and add plugins in the web page.

## Data

`homebridge` in the fast drive's app data folder holds the configuration, plugins and HomeKit pairings. The backup covers it.

## If it breaks

### Accessories show "No Response" away from home

Apple Home reaches them from outside only through a HomeKit hub (an Apple TV or HomePod) on your LAN. Tailscale does not replace it.
