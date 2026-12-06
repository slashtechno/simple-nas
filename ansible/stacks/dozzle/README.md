# Dozzle

A read-only log viewer for every container on the host ([Dozzle](https://dozzle.dev)), at `https://dozzle.<first private domain>` behind the Tinyauth login.

## Turn it on

Add `dozzle` to the host's `stacks`, after `caddy` and `tinyauth`. The host needs a `caddy_private_domains` entry. Then deploy:

```bash
just deploy dozzle --limit pinas   # this one stack, on the host pinas
```

Dozzle has no login of its own. It takes the user from the `Remote-User` header Tinyauth sets, so only Caddy shares its network and it publishes no port.

## Data

`dozzle_data_dir` (fast drive) holds each user's Dozzle settings. The backup covers it, and little is lost without it. The logs themselves stay with Docker, which rotates them.

## Settings worth knowing

None beyond the data folder (`just settings dozzle`).

Dozzle reads the Docker socket. The mount is read-only, but that does not limit the Docker API: treat everyone who may sign in to Tinyauth as able to read every container's logs.

## If it breaks

### Tinyauth is down and Dozzle cannot be opened

Read the logs on the host instead:

```bash
docker logs --tail 100 -f <container>   # --tail: the last 100 lines; -f: keep following
```
