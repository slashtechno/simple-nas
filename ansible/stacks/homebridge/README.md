# Homebridge

HomeKit for devices Apple does not support.

## Turn it on

1. Add `homebridge` to the host's `stacks`, then deploy.
2. Open `http://<host>:8581` (plain HTTP), log in with `admin`/`admin` and change the password at once.
3. Set the HomeKit PIN and add plugins in the UI. They live in `homebridge_data_dir` and survive deploys.

```bash
just deploy homebridge --limit pinas   # deploy this one stack to the host pinas
```

- It uses the host's network, which HomeKit discovery needs, so it has no Caddy name and no tunnel hostname.
- Apple Home away from home needs a HomeKit hub (Apple TV or HomePod) on your LAN. Tailscale does not replace it.
