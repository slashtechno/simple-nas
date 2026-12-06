# Homepage

A start page ([Homepage](https://gethomepage.dev)) with a tile for each web app on every host and a dot that shows whether it answers, at `https://homepage.<first private domain>` behind the Tinyauth login.

## Turn it on

Add `homepage` to the `stacks` of one host, last in the list, after `caddy` and `tinyauth`. The host needs a `caddy_private_domains` entry. Then deploy:

```bash
just deploy homepage --limit pinas   # this one stack, on the host pinas
```

The deploy reads the `homepage.*` labels (`name`, `href`, `icon`, `description`) of the running containers on every host in the inventory and writes one group of tiles per host. A stack made in Dockge gets a tile from the same labels. Homepage has no Docker socket, so a new app's tile appears at the next deploy of `homepage`.

## Data

None. A deploy writes every file Homepage reads, so an edit made on the host is lost and nothing needs a backup.

## Settings worth knowing

- `homepage_links`: tiles of your own, in a "Links" group after the containers' tiles.

  ```yaml
  homepage_links:
    - {name: Router, href: "http://192.168.1.1", icon: mdi-router, monitor: true}   # description and icon are optional; monitor shows the dot
  ```

- `homepage_host`: one more address Homepage answers on, besides its Caddy names.

## If it breaks

### Host validation failed

Homepage answers only on its Caddy names and `homepage_host`. Set `homepage_host` to the address you open it at, such as a name in `caddy_sites`.

### An app has no tile

The app started after the last deploy of `homepage`, its host was down during that deploy, or its container has no `homepage.name` label. Deploy `homepage` again.
