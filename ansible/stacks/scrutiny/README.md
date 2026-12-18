# Scrutiny

A dashboard of every drive's SMART health and history ([Starosdev's fork](https://github.com/Starosdev/scrutiny) of Scrutiny), with an alert when a drive starts failing, at `https://scrutiny.<first private domain>` behind the Tinyauth login. Scrutiny has no login of its own.

## Turn it on

1. For alerts, set `scrutiny_alert_to` to the name of an `ntfy_destinations` entry ([alerts.md](../../../docs/alerts.md)).
2. [Turn the stack on](../README.md#turn-a-stack-on), then send a test alert on the host:

   ```bash
   docker exec scrutiny curl -X POST localhost:8080/api/health/notify   # -X POST: ask Scrutiny to send a test alert
   ```

3. In the dashboard's settings, set Repeat Notifications to off: a failing drive then alerts when its failing value changes, not at every reading (`scrutiny_collect_schedule`, every 6 hours).

It reads every drive, one plugged in later included. What the SMART counters mean, and how to read them through a USB adapter: [drive-health.md](../../../docs/drive-health.md#read-a-drives-smart-counters).

## Data

- `scrutiny_config_dir` (fast drive): its settings and the overrides you set per drive. The backup covers it.
- `scrutiny_influx_dir` (fast drive): the SMART history. The backup leaves it out; the next readings start it again.

## If it breaks

### Scrutiny shows a failed drive but `smartctl -H` says PASSED

Scrutiny also fails a drive on one attribute, such as `Current_Pending_Sector` (197), that Backblaze's drive statistics tie to a high failure rate. A small, stable count can stay; a rising one means replace the drive ([what the counters mean](../../../docs/drive-health.md#read-a-drives-smart-counters)). Override the attribute only in the first case.

### The same alert arrives at every reading

Repeat Notifications is on (step 3 of [Turn it on](#turn-it-on)). To quiet one drive instead, its page overrides one attribute: Ignore, Force passed, or Acknowledge current value, which stops the alerts until the value changes.
