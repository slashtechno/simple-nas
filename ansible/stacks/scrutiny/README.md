# Scrutiny

Drives count their own errors and wear, which is called SMART. Scrutiny reads those counters from every drive, keeps their history on a web page, and can alert you when a drive starts to fail. This is [Starosdev's version](https://github.com/Starosdev/scrutiny) of it, at `https://scrutiny.<private domain>`, behind the Tinyauth login.

## Turn it on

1. To get alerts, set `scrutiny_alert_to` in `vars.yml` to the name of one of your `ntfy_destinations` ([alerts.md](../../../docs/alerts.md#choose-where-alerts-go)).
2. [Turn the stack on](../README.md#turn-a-stack-on).
3. In the settings on Scrutiny's page, turn **Repeat Notifications** off. You then get an alert when a failing value changes, and not every 6 hours, when it reads the drives.
4. Send a test alert, on the server:

   ```bash
   docker exec scrutiny curl -X POST localhost:8080/api/health/notify   # -X POST: ask Scrutiny to send a test alert
   ```

Scrutiny also finds drives that you plug in later. [drive-health.md](../../../docs/drive-health.md#read-a-drives-smart-counters) explains what the counters mean, and how to read them from a drive in a USB case.

Scrutiny has no login of its own, so don't publish a port for it.

## Data

- **`<fast drive>/appdata/scrutiny/config`** has its settings, including the exceptions you make for a drive. The backup covers it.
- **`<fast drive>/appdata/scrutiny/influxdb`** has the history. The backup leaves it out, so after a restore the history starts again.

## If it breaks

### Scrutiny shows a failed drive but `smartctl -H` says PASSED

`smartctl -H` shows the drive's own verdict, which often comes late. Scrutiny is stricter. It also reports a drive when a single counter, such as `Current_Pending_Sector` (197), has a value at which many drives fail, according to the statistics of the company Backblaze.

Look at the [counter](../../../docs/drive-health.md#read-a-drives-smart-counters) over time. If it is small and doesn't change, you can keep the drive and make an exception, as below. If it rises, replace the drive.

### The same alert arrives at every reading

**Repeat Notifications** is on. Turn it off in Scrutiny's settings (step 3 of [Turn it on](#turn-it-on)).

To quiet a single counter of one drive, open the drive's page and make an exception for it. You can choose Ignore, Force passed, or Acknowledge current value. The last one is the safest, because you get an alert again when the value changes.
