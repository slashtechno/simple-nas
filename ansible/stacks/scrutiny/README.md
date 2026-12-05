# Scrutiny

A dashboard of every drive's SMART health and history ([Starosdev fork](https://github.com/Starosdev/scrutiny) of AnalogJ/scrutiny), with an alert when a drive starts failing.

## Turn it on

1. Add `scrutiny` to the host's `stacks`. It needs `caddy` and `tinyauth` in `stacks` and a `caddy_private_domains` entry: it has no login of its own.
2. Optional: `scrutiny_alert_to` names an `ntfy_destinations` entry to alert when a drive's SMART status fails.
3. Deploy, and open `https://scrutiny.<first private domain>`.

```bash
just deploy scrutiny --limit pinas   # deploy this one stack to the host pinas
```

- It reads every drive, including one plugged in later, every 6 hours (`scrutiny_collect_schedule`, a cron expression; default `0 */6 * * *`).
- SMART passes through a USB enclosure only for some bridges ([checking a drive over USB](../../../docs/drives.md#checking-a-drive-over-usb)).
- A failing drive alerts at every reading until you fix or override the cause. A stopped Scrutiny sends nothing.

```bash
docker exec scrutiny curl -X POST localhost:8080/api/health/notify   # on the host: send a test alert
```

<details>
<summary>Scrutiny shows a failed drive but <code>smartctl -H</code> says PASSED</summary>

- Scrutiny also fails an attribute such as `Current_Pending_Sector` (197) that Backblaze's fleet data ties to a high failure rate.
- The device page can override one attribute: Ignore, Force passed, or Acknowledge current value (the fork's README has the details). Acknowledge stops the alerts, and the attribute fails again if its value changes.
- What the counters mean: [../../../docs/drives.md](../../../docs/drives.md#drive-damage-and-wear).
- The backup covers `scrutiny_config_dir` and leaves out the history in `scrutiny_influx_dir`.

</details>
