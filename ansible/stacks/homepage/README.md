# Homepage

A start page ([Homepage](https://gethomepage.dev)) with a tile for each web app on every host, and a dot that shows whether it answers.

## Turn it on

1. Add `homepage` to the `stacks` of one host, last in the list. It needs `caddy` and `tinyauth` in `stacks` and a `caddy_private_domains` entry: it has no login of its own.
2. Deploy, and open `https://homepage.<first private domain>`.

```bash
just deploy homepage --limit pinas   # deploy this one stack to the host pinas
```

- **Tiles** come from the `homepage.*` labels of the running containers on every host in the inventory's `servers` group, one group per host. A stack you make in Dockge gets a tile from the same labels (`homepage.name`, `homepage.href`, `homepage.icon`, `homepage.description`).
- **A new tile** shows after the next deploy of Homepage's host. A host that is down at that deploy shows no tiles until the next one.
- **Your own tiles** go in `homepage_links`, a "Links" group:

```yaml
homepage_links:
  - {name: Router, href: "http://192.168.1.1", icon: mdi-router, monitor: true}   # description is optional; monitor shows the dot
```

<details>
<summary>Gotchas</summary>

- **The address must match.** Homepage answers only on its Caddy names and `homepage_host` (default: the address Ansible reaches the host at). Any other address gets a host validation error: set `homepage_host` to the one you use, such as a name in `caddy_sites`.
- **A deploy rewrites every file Homepage reads,** so edits on the host are lost. There is no Homepage login or widget: Tinyauth is the login, and the page holds only links.

</details>
