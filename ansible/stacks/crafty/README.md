# Crafty

Minecraft servers in one container, managed from a web panel ([Crafty Controller](https://craftycontrol.com)), at `https://crafty.<first private domain>` behind the Tinyauth login and then Crafty's own.

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on).
2. Sign in to the panel with the first admin login, which is in `<crafty_data_dir>/config/default-creds.txt` on the host. Change the password in the panel, then delete the file.
3. Create a server in the panel on a port inside `crafty_mc_ports`.

Players join at `<host>:<port>` over the LAN, Tailscale or a router port-forward of the game port. The panel has no host port: it opens only at its name, behind the login.

Bedrock servers use UDP: publish `"19132:19132/udp"` in `config/stacks/crafty/compose.override.yml` ([extending.md](../../../docs/extending.md#change-a-shipped-stack)).

## Data

`crafty_data_dir` (primary drive) holds the servers, worlds and configuration. The backup covers it, except `backups/`: Crafty's own backup archives would grow the repository. To keep them, add `- !<crafty_data_dir>/backups` to `restic_local_extra_rules` ([backups.md](../../../docs/backups.md)). A world is copied while its server runs.

## If it breaks

- **Players cannot connect to a server:** its port is outside `crafty_mc_ports`, or it is a Bedrock server without the UDP port published.
- **A server stops or restarts under load:** all servers together reached `crafty_memory_limit`. Lower the servers' memory in the panel so their sum fits, or raise the limit.
