# Isolated login networks: one network per app behind the login, cookies stripped everywhere, larger address pools

> **Status: active plan. The code is on the branch `isolated-login-networks`, not merged and not deployed. Left: the owner's go-ahead to merge, then the steps below on pinas and pi4; delete this file after them; git history keeps it.** It records one migration's steps, not conventions: the rules are in AGENTS.md and the code.

## Goal

1. An app behind the login can be reached by Caddy and nothing else: it is alone on `login-<stack>`. Dozzle and Glances trust a header or have no login, so a neighbour must not reach them.
2. No app but Tinyauth receives Tinyauth's cookies, so none can reuse a session.
3. Docker hands out /24 networks, so the extra networks never exhaust its address pools.

## What changes on a host

- `tinyauth-admin` goes: Dockge moves to `login-dockge`.
- `tinyauth-apps` stays only where Dockge runs, for the stacks made in it (on pi4, one runs). On pinas nothing uses it after the deploy.
- `/etc/docker/daemon.json` gains `default-address-pools`: the deploy restarts Docker, so every container restarts once.

## Steps, per host (pinas first, then pi4)

1. On a host with encrypted folders, check they are unlocked (`just encryption-status pi4`): the Docker restart starts every container again. Preview, and read it for anything beyond the expected: networks created, stacks recreated, daemon.json changed.

   ```bash
   just preview '' --limit pinas
   ```

2. Deploy everything, not one stack: Immich, Gitea, ntfy and Copyparty import `strip_login_cookie`, which Caddy has only after its own deploy (first in `stacks` on both hosts), and Caddy ignores a config that imports a missing snippet. Base restarts Docker; the stacks role creates the `login-*` networks, Caddy joins them, each stack behind the login moves onto its own.

   ```bash
   just deploy '' --limit pinas
   ```

3. Remove the networks nothing uses any more (on the host). `docker network rm` refuses one a container is still on, so a refusal means something was missed: look before forcing.

   ```bash
   docker network inspect tinyauth-admin --format '{{range .Containers}}{{.Name}} {{end}}'   # expect nothing
   docker network rm tinyauth-admin
   docker network rm tinyauth-apps   # pinas only; on pi4 it stays for the stack made in Dockge
   ```

4. Check: `docker network ls` shows one `login-<stack>` per stack behind the login, and `docker inspect caddy` lists them all; each name behind the login opens after sign-in; on pi4, the sites of the stack made in Dockge still open; Immich, Gitea and ntfy work as before.
