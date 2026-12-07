# Beszel

The host's CPU, memory, temperatures, network, containers and how full each drive is, with history and alerts ([Beszel](https://beszel.dev)), at `https://beszel.<first private domain>` behind the Tinyauth login.

Two containers: the hub, the web page that keeps the history, and the agent, which reads the host. They talk through a socket in a volume they share, so neither publishes a port. The deploy gives the hub its SSH key and its list of systems (this host) before its first start, so it works with nothing to set up.

## Turn it on

[Turn the stack on](../README.md#turn-a-stack-on): add `beszel` to the host's `stacks`, then deploy it with Tinyauth (which opens the new name) and Homepage (which reads its tile):

```bash
just deploy tinyauth,beszel,homepage --limit pinas
```

## Who may use it, and what they can do

Beszel has one account, and everyone Tinyauth lets through to `beszel.<domain>` is signed in as it. Who that is follows `app_users` like any other app ([login.md](../../../docs/login.md#decide-who-may-open-an-app)).

That account is Beszel's admin. It can change Beszel's own data (alert rules, where alerts go, the systems listed, which the next deploy puts back) and read the host's figures, its systemd units, each container's logs and details. It cannot run a command or start or stop a container.

A container's details include its labels, and Copyparty's sign-on key is one (`caddy.reverse_proxy.header_up`). The key works only from inside the Docker network, but give Beszel to the people you would trust with the host.

## Set up alerts

Alerts are Beszel's, set in its web page: on a system, the bell sets the rules (a drive fuller than a share, a host that stops reporting); **Settings**, **Notifications** sets where they go. For your ntfy server, paste the destination in Shoutrrr's form:

```
ntfy://:<token>@ntfy.pinas.example.com/alerts
```

`<token>` is the ntfy token; add `?scheme=http` for a plain-http server.

They live in Beszel's database, which the backup covers; the deploy does not set them.

## Data

- `beszel_data_dir` (fast drive): the account, alert rules, history, `config.yml` and the hub's SSH key. The backup covers it. Without it, the history starts over and you set the alerts again.
- `beszel_agent_dir` (fast drive): the agent's identity.

## Settings worth knowing

- **Drives:** every `drives` entry with a `uuid` shows under its mount point's last name (`/mnt/t7` as `t7`). The agent mounts the folder that holds the drives, read-only, so a missing drive does not stop it. A drive added to `drives` shows after the next deploy of `beszel`.
- **No SMART data:** the agent would need read access to every raw drive (all its data, past file permissions) and `SYS_ADMIN`. [Scrutiny](../scrutiny/README.md) and the daily disk check ([drive-health.md](../../../docs/drive-health.md)) already read SMART.
- **One host:** each host that runs the stack has its own Beszel, watching itself.

## If it breaks

### The host shows as down

The hub reaches the agent through the shared socket. Read both logs on the host:

```bash
docker logs beszel         # the hub: "Systems synced with config.yml", then the connection
docker logs beszel-agent   # the agent: the socket it listens on, and any key it refused
```

### Beszel shows a login form

The account does not exist: the hub's data was made before the deploy set the account, or under another `ACCOUNT_EMAIL`. Stop the stack, move `beszel_data_dir` aside and deploy `beszel` again; the history starts over.
