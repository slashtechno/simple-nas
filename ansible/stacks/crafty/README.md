# Crafty

Minecraft servers in one container, managed from a web panel ([Crafty Controller](https://craftycontrol.com)), at `https://crafty.<first private domain>` behind the Tinyauth login and then Crafty's own.

## Turn it on

1. Add `crafty` to the host's `stacks`, after `caddy` and `tinyauth`. The host needs a `caddy_private_domains` entry.
2. Deploy:

   ```bash
   just deploy crafty --limit pinas   # this one stack, on the host pinas
   ```

3. Sign in to the panel with the first admin login, which is in `<crafty_data_dir>/config/default-creds.txt` on the host. Change the password in the panel, then delete the file.
4. Create a server in the panel on a port inside `crafty_mc_ports`.

Players join at `<host>:<port>` over the LAN, Tailscale or a router port-forward of the game port. Never forward the panel's port.

## Data

`crafty_data_dir` (primary drive) holds the servers, worlds and configuration. The backup covers it, except `backups/`: Crafty's own backup archives would grow the repository. To keep them, add `- !<crafty_data_dir>/backups` to `restic_local_extra_rules` ([backups.md](../../../docs/backups.md)).

A world is copied while its server runs. Restore: [recover.md](../../../docs/recover.md).

## Settings worth knowing

- `crafty_memory_limit`: the cap for all servers together. Leave room for the host's other apps ([host.md](../../../docs/host.md)).
- `crafty_mc_ports`: the game ports published on the host, as a range. Each port costs one small process, so keep the range short.
- `crafty_port`: the panel's own port on the host (HTTPS, self-signed), with Crafty's login only.
- Bedrock servers use UDP: publish `"19132:19132/udp"` in `config/stacks/crafty/compose.override.yml` ([extending.md](../../../docs/extending.md#change-a-shipped-stack)).

The rest: `just settings crafty`.

## If it breaks

### Players cannot connect to a server

The server's port is outside `crafty_mc_ports`, or it is a Bedrock server without the UDP port published.

### A server stops or restarts under load

All servers together reached `crafty_memory_limit`. Lower the servers' memory in the panel so their sum fits, or raise the limit.
