# Dozzle

[Dozzle](https://dozzle.dev) shows the logs of every container on the server in a browser. It is at `https://dozzle.<private domain>`, behind the Tinyauth login.

## Turn it on

[Turn the stack on](../README.md#turn-a-stack-on).

Everyone who can open Dozzle can read the logs of every app. Those are the people whom `app_users` names for `dozzle` or under `"*"` ([login.md](../../../docs/login.md#decide-who-may-open-an-app)). Dozzle has no login of its own, so don't publish a port for it.

If Caddy or Tinyauth is down, you can still open Dozzle [through SSH](../../../docs/web-access.md#reach-an-app-without-caddy-or-the-login), and read there what is wrong with them:

```bash
just tunnel pinas dozzle 8080   # then open http://localhost:8080
```

## Data

`<fast drive>/appdata/dozzle` has Dozzle's settings, and the backup covers it. The logs are not in it. Docker keeps those, and deletes the oldest lines when they grow too large.
