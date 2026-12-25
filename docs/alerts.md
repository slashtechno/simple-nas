# Alerts

Push messages to your phone, through [ntfy](https://ntfy.sh), when a backup, a drive or the network needs you. Optional: every fact an alert carries is also in a `just` recipe or the system log (the last column below). Switch: each sender's `<sender>_alert_to` (default `""`, off). Settings: `just settings alert`, `just settings ntfy`. Needs: a topic on any ntfy server: ntfy.sh, one you run elsewhere, or the `ntfy` stack here (it needs no other stack).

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

Each sender's `<sender>_alert_to` names one topic in `ntfy_destinations`. The host's scripts send through `/opt/stacks/scripts/alert.sh`, which reads the addresses and tokens from `alert.conf` beside it. It writes the message to the system log first, so a `system` alert with no destination still leaves a record, and puts the host's name before each title. A stack with its own `_alert_to` sends from its container.

| Setting | Alerts when | Title | Without an alert |
|---|---|---|---|
| `system_alert_to` | A stack's database dump failed; the backup ran | `dump failed` | [backups.md](./backups.md#error-dump-script-name-failed) |
| `system_alert_to` | A backup job failed | `backup failed` | The alert's own text, `journalctl -u <job>` |
| | A backup or check did not run within its limit ([backups.md](./backups.md)) | `backup stale` | `just backups <host>` (LATE), `journalctl -t backup` |
| | A drive is full or has errors ([drive-health.md](./drive-health.md)) | `drive problems` | `just disks <host>` |
| | The network is back after an outage ([network.md](./network.md#turn-on-the-connectivity-watchdog)) | `connectivity restored` | `journalctl -t connectivity` |
| `unlock_alert_to` | A folder is still locked two minutes after boot ([encryption.md](./encryption.md)) | `encrypted folders need attention` | `just encryption-status <host>` |
| `scrutiny_alert_to` | A drive's SMART status fails ([Scrutiny](../ansible/stacks/scrutiny/README.md)) | Scrutiny's own | Scrutiny's dashboard |

## Choose where alerts go

Any ntfy server works; nothing here needs the `ntfy` stack. In `config/group_vars/all/vars.yml`, so every host sends alike:

```yaml
ntfy_destinations:
  public: {url: "{{ vault_ntfy_public_url }}"}                                            # ntfy.sh, free: https://ntfy.sh/<topic>; the topic is the secret
  paid: {url: "https://ntfy.sh/<topic>", token: "{{ vault_ntfy_sh_token }}"}              # ntfy.sh with an account, or any other server: its access token
  home: {url: "https://ntfy.pinas.example.com/alerts", token: "{{ vault_users.hosts.token }}"}   # the ntfy stack here: the token of its `hosts` login
system_alert_to: home
unlock_alert_to: home
scrutiny_alert_to: home
```

Each url is a full topic address, so each sender can use its own topic. Deploy the roles that send, then run the same deploy after changing a destination or a sender's setting:

```bash
just deploy base,encryption   # base writes alert.conf, encryption the after-boot job; add scrutiny and ntfy if the host runs those stacks
```

- A host's own `ntfy_destinations` replaces the shared one whole: list every name that host uses.
- Use `https://` or a tailnet address (`http://pinas:8090/alerts`, ntfy's host port), because the token travels in the request.
- A topic on a public server works like a password. Keep its address in the vault.
- A server that has users but no tokens takes them in the url (`https://user:password@host/topic`); prefer a token.

A stack of your own gets a sender the same way: [extending.md](./extending.md#send-alerts-from-it).

## Run your own ntfy server

1. Check that [`vault_users`](./login.md#add-a-user-or-change-a-password) has each login the server admits: `just setup` made `you-phone`, you in the ntfy app, and `hosts`, whose token every host sends its alerts with. ntfy checks a name and a password or token itself, so it takes plain entries only and the deploy stops for one with `tinyauth_login`.
2. Add `ntfy` to the host's `stacks`, and set who may use which topics in its `vars.yml`:

   ```yaml
   ntfy_access:
     you-phone: {"*": rw}        # read and write every topic
     hosts: {"*": wo}            # post to every topic, read none
     alice-phone: {alerts: ro}   # read one topic (another person's ntfy app)
   ```

   Each user's value maps a topic, or `*` for every topic, to `rw` (read and write), `ro` (read), `wo` (post) or `deny`. The server admits only these users. The default admits only `hosts`, and a host's own value replaces it whole, so keep `hosts` in it.

3. Deploy, and again after a change:

   ```bash
   just deploy ntfy --limit pinas
   ```

Phones subscribe at one address, `NTFY_BASE_URL` in ntfy's `compose.yml` (iPhone push is keyed by it): `https://ntfy.<private domain>`. On a host without `caddy` or a `private_domain` the deploy stops until you give one, the host port, which is unencrypted, so use it over the tailnet or your own network only:

```yaml
# config/stacks/ntfy/compose.pinas.yml
services:
  ntfy:
    environment:
      NTFY_BASE_URL: http://pinas:8090
```

## Set up the phone

1. For the `ntfy` stack here, put the phone on a network that reaches `NTFY_BASE_URL` (the tailnet, or for a host port the home network); ntfy.sh needs nothing.
2. In the ntfy app, add the server: `NTFY_BASE_URL` with the name `you-phone` and its password from `vault_users`, or ntfy.sh (with your account, for a paid topic).
3. Subscribe to the topic in the destination's url.

## Send a test alert

On the host:

```bash
/opt/stacks/scripts/alert.sh system test "test alert" "hello"   # sender, system log tag, title, message
```

Scrutiny's test is in [its README](../ansible/stacks/scrutiny/README.md).

## Limits

- Nothing reports a host that is down or off the network: every sender runs on the host itself.
- A send gives up after 15 seconds and is not retried.
- iPhone push for a self-hosted server passes through ntfy.sh, which sees a message ID and a hash of the topic, never the message. Taking the `NTFY_UPSTREAM_BASE_URL` line out of ntfy's `compose.yml` stops that; the iPhone then shows messages only when the app refreshes.

## If it breaks

### An alert did not arrive

Send a [test alert](#send-a-test-alert), then read the log on the host:

```bash
journalctl -t test -n 5   # the message, and below it "the alert could not be sent to ntfy" with curl's reason
```

| The log shows | Cause |
|---|---|
| Only the message, and the sender has no destination | `just settings alert_to` shows who sets what; deploy `base` after a change |
| Only the message, and the sender has a destination | It was sent. Check the phone: on a network that reaches the server, subscribed to the same topic at the same server address. On an iPhone, that address must equal `NTFY_BASE_URL` |
| `403` | The token or login is wrong |
| A timeout or a name that does not resolve | The host cannot reach the url: the ntfy server is down, or on a network the host cannot reach |

### ntfy restarts with `failed to provision tokens: UNIQUE constraint failed`

A token moved to another user in `vault_users`, and ntfy's user database still gives it to the old one. Everything in that database comes from `ntfy_access` and `vault_users` at each start, so set it aside and let ntfy write it again:

```bash
docker stop ntfy
sudo mv /mnt/fast/appdata/ntfy/user.db /mnt/fast/appdata/ntfy/user.db.old   # rebuilt at the next start
sudo rm -f /mnt/fast/appdata/ntfy/user.db-wal /mnt/fast/appdata/ntfy/user.db-shm
docker start ntfy
```

