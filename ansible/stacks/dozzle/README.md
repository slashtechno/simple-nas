# Dozzle

A read-only log viewer for every container on the host ([Dozzle](https://dozzle.dev)), at `https://dozzle.<private domain>` behind the Tinyauth login.

## Turn it on

[Turn the stack on](../README.md#turn-a-stack-on).

Dozzle has no login of its own, so it is on a network only Caddy shares and publishes no port. When Caddy or Tinyauth is down, `just tunnel <host> dozzle 8080` opens it over SSH ([web-access.md](../../../docs/web-access.md#reach-an-app-without-caddy-or-the-login)).

Dozzle reads the Docker socket. The mount is read-only, but that does not limit the Docker API: everyone who may open Dozzle can read every container's logs. That is the people `app_users` names for `dozzle` or under `"*"` ([login.md](../../../docs/login.md#decide-who-may-open-an-app)).

## Data

`dozzle` in the fast drive's app data folder holds Dozzle's settings. The backup covers it, and little is lost without it. The logs themselves stay with Docker, which rotates them.
