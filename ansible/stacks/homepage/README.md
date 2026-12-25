# Homepage

[Homepage](https://gethomepage.dev) is a start page with a tile for each web app, on all your servers. A dot on each tile shows whether the app answers. It is at `https://homepage.<private domain>`, behind the Tinyauth login.

## Turn it on

[Turn the stack on](../README.md#turn-a-stack-on) on one server, and keep `homepage` last in its `stacks`.

The tiles are made while Homepage is deployed. The deploy looks at the running containers on every server and makes a tile for each one that has [`homepage.*` labels](../../../docs/apps.md#give-it-a-homepage-tile), including those of stacks you made in Dockge. After you add an app or change a label, deploy the app and then Homepage:

```bash
just deploy homepage --limit pinas
```

## Data

None that needs a backup. The deploy writes all of Homepage's files, so don't edit them on the server. The page's look is set in `settings.yaml.j2` in this folder.

## If it breaks

### Host validation failed

Homepage answers only at the addresses in `HOMEPAGE_ALLOWED_HOSTS`, in its [Compose file](../../../docs/apps.md#change-a-shipped-stack). Add the address that you open it at, such as a name you made in `caddy_sites`.

### An app has no tile

Check that the app is running and that its container has the label `homepage.name`. Then deploy `homepage` again. Apps on another server are missing if that server was off during the last deploy of Homepage.
