# Crafty

[Crafty Controller](https://craftycontrol.com) runs Minecraft servers and gives you a web page to manage them, at `https://crafty.<private domain>`. You sign in twice: on the Tinyauth login page, and then in Crafty itself.

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on).
2. Read the first admin password on the server, and sign in to the panel with it:

   ```bash
   sudo cat /mnt/primary/appdata/crafty/config/default-creds.txt   # /mnt/primary: your drive with the role primary
   ```

3. Change the password in the panel, then delete that file.
4. Create a Minecraft server in the panel. Give it a port from 25565 to 25575, because only those are open.

Players join at `<server's address>:<port>`, from your home network or over Tailscale. To let others in from the internet, forward the game's port on your router.

### Run a Bedrock server

Bedrock, the edition for phones and consoles, uses another port and UDP. Open it in a file of your own, then deploy `crafty`:

```yaml
# config/stacks/crafty/compose.override.yml
services:
  crafty:
    ports: ["19132:19132/udp"]
    x-open-ports: [19132]   # tells the deploy that this port is meant to skip the login page
```

## Data

The servers, worlds and Crafty's settings are in `<primary drive>/appdata/crafty`, and the backup covers them. A world is copied while its server runs.

The folder `backups/` in there is left out. It holds the archives that Crafty makes itself, and those would make the backup grow quickly. To back them up anyway, delete the `x-not-backed-up` lines in `compose.yml`.

## If it breaks

### Players cannot connect to a server

Check that the server's port is between 25565 and 25575. For a Bedrock server, check that you [opened its UDP port](#run-a-bedrock-server).

### A server stops or restarts under load

All the Minecraft servers together may use only as much memory as `mem_limit` in `compose.yml` allows. Give each server less memory in the panel, so that the sum fits, or raise the limit.
