# Dockge

A web UI to make and run your own Compose stacks ([Dockge](https://github.com/louislam/dockge)).

## Turn it on

1. Add `dockge` to the host's `stacks`. It needs `caddy` and `tinyauth` in `stacks` and a `caddy_private_domains` entry.
2. Deploy, open `https://dockge.<first private domain>` and create the first account.
3. Deploy again: it switches Dockge's own login off, and the Tinyauth login is its only one.

```bash
just deploy dockge --limit pinas   # deploy this one stack to the host pinas
```

- **Your stacks** are plain `compose.yaml` files in `dockge_stacks_dir` (`<fast drive>/stacks`), one folder each, and the backup covers them. They are yours, not Ansible's: `just remove` on Dockge leaves them, and deleting a stack is deleting its folder.
- **A name for your app:** join the `services` network and add `caddy` labels ([../../../docs/web-and-login.md#web-addresses-and-https](../../../docs/web-and-login.md#web-addresses-and-https)). `homepage.*` labels give it a [Homepage](../homepage/README.md) tile.
- **If Tinyauth is down,** Dockge has no way in from a browser. Use ssh and `docker compose` in the stack's folder.

<details>
<summary>Risk</summary>

Dockge has the Docker socket, so it controls every container on the host. That is why only Caddy shares its network and it publishes no port: do not publish one in a `compose.override.yml`. Anyone who can make a stack can also give it a Caddy name with labels.

</details>
