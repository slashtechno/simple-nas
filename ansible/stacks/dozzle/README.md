# Dozzle

A read-only log viewer for every container on the host ([Dozzle](https://dozzle.dev)), at `https://dozzle.<first private domain>` behind the Tinyauth login. To run it, [turn the stack on](../README.md#turn-a-stack-on).

Dozzle has no login of its own. It takes the user from the `Remote-User` header Tinyauth sets, so only Caddy shares its network and it publishes no port.

Dozzle reads the Docker socket. The mount is read-only, but that does not limit the Docker API: treat everyone who may sign in to Tinyauth as able to read every container's logs.

## Data

`dozzle_data_dir` (fast drive) holds each user's Dozzle settings. The backup covers it, and little is lost without it. The logs themselves stay with Docker, which rotates them.
