# Scrutiny

Scrutiny reads the [health counters (SMART)](../../../docs/drive-health.md#read-a-drives-smart-counters) of every drive, keeps their history on a web page, and can alert you when a drive starts to fail. This is [Starosdev's version](https://github.com/Starosdev/scrutiny) of it, at `https://scrutiny.<private domain>`.

## Turn it on

1. To get alerts, set [`scrutiny_alert_to`](../../../docs/alerts.md#choose-where-alerts-go).
2. [Turn the stack on](../README.md#turn-a-stack-on).
3. In the settings on Scrutiny's page, turn **Repeat Notifications** off. Otherwise you get the same alert every 6 hours, each time it reads the drives.
4. Send a test alert, on the server:

   ```bash
   docker exec scrutiny curl -X POST localhost:8080/api/health/notify   # -X POST: ask Scrutiny to send a test alert
   ```

Its settings are in `<fast drive>/appdata/scrutiny/config`, which the backup covers. The history, in `influxdb` beside it, is not backed up, so it starts again after a restore.

## If it breaks

### Scrutiny shows a failed drive but `smartctl -H` says PASSED

`smartctl -H` shows the drive's own verdict, which often comes late. Scrutiny also reports a drive when a single counter, such as `Current_Pending_Sector` (197), has a value at which many drives fail.

Look at that counter over time. If it rises, replace the drive. If it is small and doesn't change, you can keep the drive and make an exception for the counter on the drive's page. Choose **Acknowledge current value**, because you then get an alert again when the value changes.
