# Crafty

Minecraft servers in one container, managed from a web panel ([Crafty Controller](https://craftycontrol.com)), at `https://crafty.<private domain>` behind the Tinyauth login and then Crafty's own.

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on).
2. Sign in to the panel with the first admin login, which is in `<primary drive>/appdata/crafty/config/default-creds.txt` on the host. Change the password in the panel, then delete the file.
3. Create a server in the panel on a port from 25565 to 25575.

Players join at `<host>:<port>` over the LAN, Tailscale or a router port-forward of the game port. The panel has no host port: it opens only at its name, behind the login.

Bedrock servers use UDP: publish `"19132:19132/udp"` under `ports:` in `compose.yml` and add `19132` to `x-open-ports` ([extending.md](../../../docs/extending.md#change-a-shipped-stack)).

## Data

`<primary drive>/appdata/crafty` holds the servers, worlds and configuration. The backup covers it, except `backups/`: Crafty's own backup archives would grow the repository. To keep them, delete the `x-not-backed-up` lines in its `compose.yml`. A world is copied while its server runs.

## If it breaks

### Players cannot connect to a server

Its port is outside 25565 to 25575, or it is a Bedrock server without the UDP port published.

### A server stops or restarts under load

All servers together reached `mem_limit` in `compose.yml`. Lower the servers' memory in the panel so their sum fits, or raise the limit.
