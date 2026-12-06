# Alerts

Push messages to your phone, through [ntfy](https://ntfy.sh), when a backup, a drive or the network needs you. Switch: each sender's `<sender>_alert_to` (default `""`, off). Settings: `just settings alert`, `just settings ntfy`. Needs: an ntfy topic, on the `ntfy` stack here or on a public server.

## How it works

```mermaid
flowchart LR
  jobs["Backup jobs, disk check, watchdog"] -->|system_alert_to| alert[alert.sh]
  unlock["unlock.sh, after boot"] -->|unlock_alert_to| alert
  alert --> log[System log]
  alert --> dest["A destination in ntfy_destinations"]
  scrutiny[Scrutiny] -->|scrutiny_alert_to| dest
  dest --> phone[ntfy app on the phone]
```

`ntfy_destinations` names the topics alerts can go to, and each sender has one setting, `<sender>_alert_to`, naming one of them. The host's scripts send through `alert.sh`, which writes the message to the system log first, so a sender with no destination still leaves a record. A stack with its own `_alert_to` sends from its container.

| Setting | Alerts when | Title | System log |
|---|---|---|---|
| `system_alert_to` | A backup job failed | `backup failed` | `journalctl -t backup` |
| | No backup succeeded for too long ([backups.md](./backups.md)) | `backup stale` | `journalctl -t backup` |
| | The daily disk check found errors ([drive-health.md](./drive-health.md)) | `Disk errors on <host>` | `journalctl -t drives` |
| | The connectivity watchdog is back online after an outage ([network.md](./network.md#turn-on-the-connectivity-watchdog)) | `connectivity restored` | `journalctl -t connectivity` |
| `unlock_alert_to` | An encrypted folder is still locked two minutes after boot ([encryption.md](./encryption.md)) | `encrypted folders need attention` | `journalctl -t unlock` |
| `scrutiny_alert_to` | A drive's SMART status fails ([Scrutiny](../ansible/stacks/scrutiny/README.md)) | Scrutiny's own | none |

`alert.sh` puts the host's name before each title.

## Run your own ntfy server

1. Add `ntfy` to the host's `stacks`. It needs `caddy` and a private domain ([web-access.md](./web-access.md#give-the-host-a-private-domain)). `just setup pinas` made its secrets: `vault_ntfy_user` and `vault_ntfy_password` in the host's vault, `vault_ntfy_token` in the shared one.
2. Set `ntfy_base_url` to the address the phone uses, such as `https://ntfy.pinas.example.com`. iPhone push is keyed by it.
3. Deploy:

   ```bash
   just deploy ntfy --limit pinas
   ```

The server admits only its one user, and the token may write to `ntfy_topic` only.

## Set up the phone

1. Put the phone on the tailnet.
2. In the ntfy app, add the server (`ntfy_base_url`) with the user and password from the host's vault.
3. Subscribe to the topic, `ntfy_topic`.

A topic on ntfy.sh needs no tailnet: subscribe to it by name.

## Choose where alerts go

In `config/group_vars/all/vars.yml`, so every host sends alike:

```yaml
ntfy_destinations:
  home: {url: "https://ntfy.pinas.example.com/alerts", token: "{{ vault_ntfy_token }}"}   # this repo's ntfy: server address, then ntfy_topic
  public: {url: "{{ vault_ntfy_public_url }}"}                                            # a topic on ntfy.sh: its address is the secret, no token
system_alert_to: home
unlock_alert_to: home
scrutiny_alert_to: home
```

```bash
just deploy base,encryption,scrutiny,ntfy   # base writes alert.sh, encryption the after-boot job, scrutiny its own setting, ntfy its token
```

Run the same deploy after changing a destination, a sender's setting or `vault_ntfy_token`. A tag for a part a host does not run does nothing.

- A host's own `ntfy_destinations` replaces the shared one whole: list every name that host uses.
- Use `https://` or a tailnet address (`http://pinas:8090/alerts`, ntfy's host port), because the token travels in the request.
- A topic on a public server works like a password. Keep its address in the vault.

A stack of your own gets a sender the same way: [extending.md](./extending.md#send-alerts-from-it).

## Send a test alert

On the host:

```bash
/opt/services/scripts/alert.sh system test "test alert" "hello"   # sender, system log tag, title, message
```

Scrutiny's test is in [its README](../ansible/stacks/scrutiny/README.md).

## Limits

- Nothing reports a host that is down or off the network: every sender runs on the host itself.
- A send gives up after 15 seconds and is not retried.
- An ntfy server whose data is in an encrypted folder cannot deliver the locked-folder alert ([encryption.md](./encryption.md)).
- iPhone push for a self-hosted server passes through ntfy.sh, which sees a message ID and a hash of the topic, never the message. `ntfy_ios_push: false` stops that; the iPhone then shows messages only when the app refreshes.

## If it breaks

### An alert did not arrive

Send a [test alert](#send-a-test-alert), then read the log on the host:

```bash
journalctl -t test -n 5   # the message, and below it "the alert could not be sent to ntfy" with curl's reason
```

| The log shows | Cause |
|---|---|
| Only the message, and the sender has no destination | `just settings alert_to` shows who sets what; deploy `base` after a change |
| Only the message, and the sender has a destination | It was sent. Check the phone: on the tailnet, subscribed to the same topic at the same server address. On an iPhone, that address must equal `ntfy_base_url` |
| `403` | The token is wrong, or the url's topic is not `ntfy_topic` |
| A timeout or a name that does not resolve | The host cannot reach the url: the ntfy host is down or off the tailnet |
