# Alerts

A server can send messages to your phone through [ntfy](https://ntfy.sh), a notification app with a server that you can use for free or run yourself. Alerts are off until you [choose where they go](#choose-where-alerts-go). `just settings alert` and `just settings ntfy` list the settings.

## How it works

Messages are sent to a topic, and your phone subscribes to that topic. You list your topics under `ntfy_destinations`, each with a name, and give each kind of alert one of those names:

| Setting | You get an alert when | More about it |
|---|---|---|
| `system_alert_to` | A backup or database dump fails, or no backup ran for too long | [backups.md](./backups.md#if-it-breaks) |
| | A drive is almost full or has errors | [drive-health.md](./drive-health.md#if-it-breaks) |
| | The network is back after an outage | [network.md](./network.md#turn-on-the-connectivity-watchdog) |
| `unlock_alert_to` | An encrypted folder is still locked two minutes after a reboot | [encryption.md](./encryption.md#unlock-after-a-boot) |
| `scrutiny_alert_to` | A drive's own health counters (SMART) report a problem | [Scrutiny](../ansible/stacks/scrutiny/README.md) |

The `system_alert_to` messages are also written to the server's system log, even when the setting is empty. Your own apps can [send alerts](#send-alerts-from-an-app-of-your-own) too.

## Choose where alerts go

Put this in `config/group_vars/all/vars.yml`, so that every server uses it. Keep only the topics you want:

```yaml
ntfy_destinations:
  public: {url: "{{ vault_ntfy_public_url }}"}   # a free topic, https://ntfy.sh/<topic>
  home: {url: "https://ntfy.pinas.example.com/alerts", login: ntfy_alerts}   # your own ntfy server
system_alert_to: home
unlock_alert_to: home
scrutiny_alert_to: home
```

- **A free topic on ntfy.sh** has no password: anyone who knows its name can read it. Choose a name nobody can guess, and keep the address in the shared vault (`just edit vault --all`):

  ```yaml
  vault_ntfy_public_url: "https://ntfy.sh/<topic>"
  ```

- **Your own server** is the [`ntfy` stack](#run-your-own-ntfy-server), which one of your servers runs for all of them. The address above is a private name, so a server must be on the tailnet to send to it. `login` is the entry in [`vault_users`](./login.md#add-a-user-or-change-a-password) to sign in with, and `just setup` made `ntfy_alerts` for this.
- **Any other ntfy server,** or a paid ntfy.sh account, needs its address, and as `login` an entry in `vault_users` with your name and password there. The password is sent with every message, so use `https://` or a tailnet address such as `http://pinas:8090/alerts`.

A server that sets its own `ntfy_destinations` doesn't use the shared list, so it must list every topic it needs.

Deploy after every change here:

```bash
just deploy base,encryption   # add scrutiny if a server runs it, and any app of your own that sends alerts
```

## Run your own ntfy server

1. Add `ntfy` to the server's `stacks`, and set who may use it in its `vars.yml`:

   ```yaml
   ntfy_access:
     you-phone: {"*": rw}        # you, in the ntfy app: read and write every topic
     ntfy_alerts: {"*": wo}      # the servers and apps: write to every topic, read none
     alice-phone: {alerts: ro}   # someone else: read only the topic "alerts"
   ```

   Nobody else gets in. Always keep `ntfy_alerts`, because the alerts are sent with it.

2. Check that each name is in [`vault_users`](./login.md#add-a-user-or-change-a-password), with a password. `just setup` made `you-phone` and `ntfy_alerts`. An entry with `tinyauth_login` can't be used, because the ntfy app can't show that login page.
3. Deploy, and again after any change:

   ```bash
   just deploy ntfy --limit pinas
   ```

The server is then at `https://ntfy.pinas.example.com`. Without Caddy or a private domain, the deploy stops with `ntfy gets NTFY_BASE_URL=...localhost`. In that case, give it the address of its port. That address is not encrypted, so use it only over the tailnet or at home:

```yaml
# config/stacks/ntfy/compose.pinas.yml
services:
  ntfy:
    environment:
      NTFY_BASE_URL: http://pinas:8090
```

## Set up the phone

1. Install the ntfy app. For your own server, also connect the phone to the tailnet.
2. For your own server, add it in the app with the address from `NTFY_BASE_URL`, the name `you-phone` and its password from `vault_users`. The address must be exactly the same, or an iPhone gets no notifications.
3. Subscribe to the topic, such as `alerts`.

## Send a test alert

On the server:

```bash
/opt/stacks/scripts/alert.sh system test "test alert" "hello"   # which setting to use, log tag, title, message
```

Use `unlock` in place of `system` to test `unlock_alert_to`. For Scrutiny, see [its README](../ansible/stacks/scrutiny/README.md).

## Send alerts from an app of your own

If your app can send alerts to ntfy, set `myapp_alert_to` in `vars.yml` to the name of one of your [`ntfy_destinations`](#choose-where-alerts-go), such as `home`. The app's Compose file can then use:

- `${MYAPP_ALERT_URL}`, `${MYAPP_ALERT_USER}` and `${MYAPP_ALERT_PASSWORD}`: the address and the login.
- `${MYAPP_ALERT_SHOUTRRR}`: all three in one `ntfy://` address, which many apps ask for. `ansible/stacks/scrutiny/compose.yml` uses it.

## Limits

- **You get no alert when a server is down or offline,** because each server sends its own.
- **An alert that can't be sent is not sent again.** The system log says so.
- **iPhone notifications from your own server go through ntfy.sh.** It sees that there is a message, but not the text or the topic's name. To stop that, remove the `NTFY_UPSTREAM_BASE_URL` line from ntfy's `compose.yml`. The iPhone then shows messages only when the app refreshes.

## If it breaks

### An alert did not arrive

Send a [test alert](#send-a-test-alert), then look at the server's log:

```bash
journalctl -t test -n 5   # -t: the log tag from the test command; -n: the last 5 lines
```

If it says `the alert could not be sent to ntfy`, the rest of the line has the reason:

| Reason | What to do |
|---|---|
| `401` | The password is wrong, or the ntfy server doesn't have this login. Deploy `ntfy` and `base`. |
| `403` | The login may not write to the topic. Check `ntfy_access`. |
| A timeout, or a name that can't be resolved | The server can't reach the ntfy server. Check the address, and that ntfy is running. |

If it shows only the message `hello`, run `just settings alert_to` to see whether the alert has a destination, and deploy `base` if you just set it. If it has one, the message was sent, so check the phone: it must reach the ntfy server and be subscribed to the same topic at the same address.
