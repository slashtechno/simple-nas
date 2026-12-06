# Homebridge

HomeKit for devices Apple does not support ([Homebridge](https://homebridge.io)), at `http://<host>:8581`. It has no Caddy name.

## Turn it on

1. Add `homebridge` to the host's `stacks` and deploy:

   ```bash
   just deploy homebridge --limit pinas   # this one stack, on the host pinas
   ```

2. Open `http://<host>:8581` (plain HTTP), sign in with `admin`/`admin` and change the password at once.
3. Set the HomeKit PIN and add plugins in the web page.

It needs no other stack. It uses the host's network, which HomeKit discovery needs, so Caddy and a Cloudflare tunnel cannot reach it.

## Data

`homebridge_data_dir` (fast drive) holds the configuration, plugins and HomeKit pairings. The backup covers it. Restore: [recover.md](../../../docs/recover.md).

## Settings worth knowing

None beyond the data folder (`just settings homebridge`). Everything else is set in Homebridge's web page.

## If it breaks

### Accessories show "No Response" away from home

Apple Home reaches them from outside only through a HomeKit hub (an Apple TV or HomePod) on your LAN. Tailscale does not replace it.
