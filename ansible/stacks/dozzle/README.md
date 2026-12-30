# Dozzle

[Dozzle](https://dozzle.dev) shows the logs of every container on the server, at `https://dozzle.<private domain>`. Everyone you [let in](../../../docs/login.md#decide-who-may-open-an-app) can read the logs of every app.

When Caddy or Tinyauth is down, you can still open Dozzle [through SSH](../../../docs/web-access.md#reach-an-app-without-caddy-or-the-login) to read what is wrong with them.

Its settings are in `<fast drive>/appdata/dozzle`, which the backup covers. The logs themselves are not backed up.
