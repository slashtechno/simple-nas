# Homepage

[Homepage](https://gethomepage.dev) is a start page with a tile for each web app on all your servers, at `https://homepage.<private domain>`. Run it on one server.

The tiles are made while Homepage is deployed, from the [`homepage.*` labels](../../../docs/apps.md#give-it-a-homepage-tile) of the containers that are running at that moment. This includes apps you made in Dockge. If an app has no tile, check that it is running and has the label `homepage.name`, then deploy `homepage` again. The apps of a server that was off during the deploy are missing until the next one.

The tile of an app on a server without a private domain links to a name that doesn't open. Point it at the app's port:

```yaml
# config/stacks/immich/compose.pinas.yml
services:
  immich_server:
    labels:
      homepage.href: http://pinas:2283
```

Don't edit Homepage's files on the server, because every deploy writes them again. Its look is set in `settings.yaml.j2` in this folder. It has no data that needs a backup.
