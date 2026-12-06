# Scrutiny

A dashboard of every drive's SMART health and history ([Starosdev's fork](https://github.com/Starosdev/scrutiny) of Scrutiny), with an alert when a drive starts failing, at `https://scrutiny.<first private domain>` behind the Tinyauth login.

## Turn it on

1. Add `scrutiny` to the host's `stacks`, after `caddy` and `tinyauth`. The host needs a `caddy_private_domains` entry: Scrutiny has no login of its own.
2. For alerts, set `scrutiny_alert_to` to the name of an `ntfy_destinations` entry ([alerts.md](../../../docs/alerts.md)).
3. Deploy, then send a test alert on the host:

```bash
just deploy scrutiny --limit pinas                                   # this one stack, on the host pinas
docker exec scrutiny curl -X POST localhost:8080/api/health/notify   # on the host; -X POST: ask Scrutiny to send a test alert
```

It reads every drive, one plugged in later included. What the SMART counters mean and which USB enclosures pass SMART through: [drive-health.md](../../../docs/drive-health.md).

## Data

- `scrutiny_config_dir` (fast drive): its settings and the overrides you set per drive. The backup covers it.
- `scrutiny_influx_dir` (fast drive): the SMART history. The backup leaves it out; the next readings start it again.

## Settings worth knowing

- `scrutiny_alert_to`: where a failing drive is reported. Empty sends nothing.
- `scrutiny_collect_schedule`: how often the drives are read, as a cron expression.

## If it breaks

### Scrutiny shows a failed drive but `smartctl -H` says PASSED

Scrutiny also fails a drive on one attribute, such as `Current_Pending_Sector` (197), that Backblaze's drive statistics tie to a high failure rate. Read [drive-health.md](../../../docs/drive-health.md) before overriding it.

### The same alert arrives at every reading

A failing drive alerts each time it is read until the cause is fixed or overridden. A drive's page can override one attribute: Ignore, Force passed, or Acknowledge current value. Acknowledge stops the alerts until the value changes.

### No alert arrives

`scrutiny_alert_to` is empty, or Scrutiny is stopped: a stopped Scrutiny sends nothing. Send the test alert above.
