# Everyday use

This is the one page to read from top to bottom, once your server is [set up](./setup.md). It takes about 15 minutes. You need to know Linux and Docker Compose a little, but not Ansible. The other pages are for looking things up.

The examples use a server called `pinas` and the domain `example.com`.

## What the system is

Everything about your servers is written in files on your laptop. The command `just deploy` connects to a server over SSH and makes it match those files.

```mermaid
flowchart LR
  subgraph laptop ["Your laptop"]
    repo["This repo<br/>the code, and apps you can choose"]
    config["config/<br/>your settings, secrets and own apps"]
  end
  subgraph server ["Each server"]
    parts["Parts of the server<br/>drives, Tailscale, backups"]
    apps["Apps in Docker"]
    drives[("Data drives")]
    parts --> drives
    apps --> drives
  end
  laptop -- "just deploy, over SSH" --> server
```

**On the laptop**, the repo has the code and the apps that are ready to use. The folder `config/` inside it has everything that is yours. The repo's git ignores that folder, so keep it in [a private git repository of its own](./config.md#keep-config-in-git).

**On the server**, each app is an ordinary Compose project in `/opt/stacks/<app>`, with its data on your data drives. Apps, backups and alerts work while the laptop is off.

## The words used here

- **Stack**: an app, as a folder with a `compose.yml` in it. A server runs the stacks named in its `stacks` setting. These pages often just say "app".
- **Host**: a server that you manage from the laptop. Its name in `config/`, such as `pinas`, is a nickname that you chose during setup.
- **Part**, or role: the code that sets up one thing on the server itself, such as the backups. Most parts have a switch.
- **Drive role**: what a drive is used for. `fast` is for databases and small files, `primary` is for large files, and `backup` is for the local backup. One drive can have several roles.
- **Tailnet**: your private Tailscale network. Your own devices are on it, wherever they are.
- **Private domain**: the domain under which a server's apps get `https://` addresses, such as `dozzle.pinas.example.com`. These addresses open only on your tailnet.
- **Behind the login**: said of an app that opens only after you sign in on the server's login page. The login page is a program called Tinyauth, and the web server that asks it is Caddy.
- **Ansible user**: the account on the server that a deploy logs in with. The backups run as this user too.

## Settings and secrets

Settings are in two files. A value in the second one applies to that server only, and it wins over the first:

- `config/group_vars/all/vars.yml` is for every server.
- `config/host_vars/pinas/vars.yml` is for one server. The apps it runs (`stacks`) and its drives are listed here.

If a setting is a list and you write it in both files, the server gets only its own list. The two are not added together.

Your files only need what you want to be different from the defaults. This command shows what there is:

```bash
just settings backup   # every setting with "backup" in its name: what it does, its default and your value
```

Open a file with `just edit`, or in your usual editor:

```bash
just edit vars --host pinas   # settings of one server
just edit vars --all          # settings of every server
```

Passwords and tokens go in the vault, an encrypted `vault.yml` beside each `vars.yml`. The same rule applies: the one for a single server wins. `just edit` opens it, and encrypts it again when you close the editor:

```bash
just edit vault --all          # secrets that every server may use
just edit vault --host pinas   # secrets of one server
```

The password that opens the vault is in `config/.vault-pass`. It is never stored in git, so keep a copy in your password manager. You can't open the vault without it.

[config.md](./config.md#the-parts) lists every part and its switch. The port, version and web address of an app are in the app's Compose file.

## What a deploy does

`just deploy` starts Ansible, which goes through a list of steps such as "this file has this content" and changes only what is different. You can deploy as often as you like, and again after a deploy failed.

A deploy has three stages:

1. **It checks your files on the laptop.** It reads the Compose file of every app and looks for mistakes, such as a secret that is missing from the vault. Most mistakes stop the deploy here, before anything on the server has changed.
2. **It sets up the server itself**: drives, Docker, Tailscale, encryption and backups. If you switched a part off, the deploy removes the files it had written for it.
3. **It deploys the apps**, in the order of the `stacks` list. For each app, it copies the folder to the server, writes a file named `.env` with the values the app needs, pulls the images and runs `docker compose up -d`.

Because a deploy writes its files again, a change that you make to them on the server is lost at the next deploy. You can try something there first, but then [copy it back to the laptop](./deploy.md#try-a-change-on-the-server).

## Make a change

Every change follows the same steps. Edit a file, then:

```bash
just check-config                   # look for mistakes, without connecting to a server
just preview dozzle --limit pinas   # show what a deploy of Dozzle would change on pinas, and change nothing
just deploy dozzle --limit pinas    # do it
```

In a preview, lines with `-` would be removed and lines with `+` would be added. It never shows the contents of an app's `.env`, because that file holds secrets.

The word after `deploy` says what to deploy. It can be the name of an app, or of a part such as `backup`. You can give several, separated by commas. Write `''` to deploy everything:

```bash
just deploy '' --limit pinas        # everything on one server
just deploy                         # everything on every server
```

If you aren't sure which parts a setting affects, deploy everything. That is always correct, only slower.

When it works, commit the change in `config/`. If you changed the repo's own files, commit those in the repo.

### Undo a change

Put the old text back and deploy the same thing again. If the change is not committed yet, git can do the first part. Run this in the `config/` folder:

```bash
git diff                              # what you changed
git restore host_vars/pinas/vars.yml  # throw away your changes to this file
```

If you did commit it, `git revert HEAD` undoes the last commit.

This brings back files and settings, but not an app's data. A new version of an app may convert its database in a way that the old version can't read, so [make a backup before a big update](./deploy.md#update-an-image).

### Remove an app

Take its name out of `stacks`, then deploy the apps as a whole. A deploy of a single app never removes another one.

```bash
just deploy stacks --limit pinas
```

This stops the app and deletes its folder in `/opt/stacks`. Its data stays on the drive, so if you add the app again it continues where it was.

## Add an app of your own

An app of your own is a folder in `config/stacks/`, with the Compose file from the app's documentation in it and a few lines changed. This example is an app without a login of its own, which you put behind the server's login page. Its documentation gives this:

```yaml
services:
  myapp:
    image: example/myapp:latest
    ports:
      - "8080:80"
    volumes:
      - ./data:/data
    environment:
      API_KEY: changeme
```

Save it as `config/stacks/myapp/compose.yml`, and change it to this:

```yaml
services:
  myapp:
    image: example/myapp:1.2.3             # a fixed version, so that it only updates when you say so
    container_name: myapp
    restart: unless-stopped
    volumes:
      - ${FAST}/appdata/myapp:/data        # on the data drive, where the backup finds it
    environment:
      API_KEY: ${MYAPP_API_KEY}            # from the vault
    labels:
      caddy: myapp.${DOMAIN}               # its address: https://myapp.pinas.example.com
      caddy.import: tinyauth_forwarder     # ask for the login first
      caddy.reverse_proxy: myapp:80        # the service above, and the port it listens on inside the container
      homepage.name: My App                # optional: a tile on Homepage
      homepage.href: https://myapp.${DOMAIN}

networks:
  default:
    name: login-${COMPOSE_PROJECT_NAME}    # copy these three lines as they are
    external: true
```

Then:

1. Put the secret in the vault with `just edit vault --host pinas`. The name matters: only entries that start with `vault_myapp_` reach the app `myapp`.

   ```yaml
   vault_myapp_api_key: "abc123"   # the real key
   ```

2. Add `myapp` to the `stacks` list in `config/host_vars/pinas/vars.yml`. `caddy` and `tinyauth` must be in the list as well. If you use `homepage`, keep it last.

   ```yaml
   stacks: [caddy, tinyauth, dozzle, myapp, homepage]
   ```

3. Check, preview and deploy. Caddy, Tinyauth and Homepage have to learn about the new app, so deploy them too:

   ```bash
   just check-config
   just preview myapp --limit pinas
   just deploy caddy,tinyauth,myapp,homepage --limit pinas   # leave out homepage if you don't run it
   ```

After that, `just deploy myapp --limit pinas` is enough, unless you change the address, who may open the app, or the tile.

There is no `ports:`, because anyone at home could use the port to go around the login. The deploy stops if you leave it in. For large files such as photos or videos, write `${PRIMARY}` instead of `${FAST}`.

A value that is not secret works the same way: `myapp_port: 8080` in `vars.yml` becomes `${MYAPP_PORT}` ([all the names you can use](./apps.md#what-a-compose-file-can-use)).

**If the app has a database**, such as Postgres or SQLite, it also needs a small script that [exports the database for the backup](./apps.md#dump-a-database).

`config.example/stacks/example` has an app like this one that really runs, if you want to try the steps first.

**If the app has its own login**, it doesn't need Tinyauth. Use [these labels and this network](./apps.md#3-the-apps-own-login) in place of the ones above, or only `ports:`. Then deploy only `myapp`, and `homepage` for a tile. With only a port, you don't need Caddy either. Some of these apps can also show a ["Sign in with Tinyauth" button](./apps.md#2-a-sign-in-with-tinyauth-button).

## Choose ports, names and networks

There are three ways to reach an app, and an app can use more than one:

| | Example | Who can reach it | What it needs |
|---|---|---|---|
| A port | `http://pinas:8080` | Your home network and your tailnet | `ports:` in the Compose file |
| A private name | `https://myapp.pinas.example.com` | Your tailnet | The `caddy` labels, and a private domain |
| A public name | `https://myapp.example.com` | Anyone on the internet | The `cloudflared` stack, and an entry in `cloudflared_ingress` |

**A private name is the best choice for most apps.** It is encrypted, works at home and away on every device that has Tailscale, and can have the login page.

**Use a port** for things that are not web pages, such as SSH or a game server, or when a device can't run Tailscale. The server has no firewall, so everyone on your home network can open a port, and what they send over plain `http://` is not encrypted.

**Use a public name** only when people without Tailscale need the app, and only for an app with a good login of its own. The steps are in [web-access.md](./web-access.md#publish-a-public-hostname). An app that relies on Tinyauth [needs more than that](./login.md#put-the-login-in-front-of-a-public-name) before you publish it.

The Docker network depends on who checks the password:

- **An app behind the login gets a network to itself**, named `login-<app>`, which only Caddy joins. Such an app believes whatever user name it is told, so another container that could reach it could go around the login page.
- **Apps with their own login share the network `stacks`.** They reach each other there by container name and the port inside the container, such as `http://ntfy:80`. The Cloudflare tunnel is on it too.

To see the result for an app, run this on the laptop:

```bash
just facts myapp   # its addresses and who may open them, its open ports, networks and data folders
```

## Follow a secret into a container

It helps to know this path when an app says that its password is wrong. The API key from the example passes through four places:

| Where | What it looks like |
|---|---|
| The vault on your laptop | `vault_myapp_api_key: "abc123"` |
| `/opt/stacks/myapp/.env` on the server, which the deploy writes | `MYAPP_API_KEY=abc123` |
| `compose.yml`, where Compose fills in the value | `API_KEY: ${MYAPP_API_KEY}` |
| Inside the container | `API_KEY=abc123` |

If the value in `.env` is wrong, look in the vault, and check that you deployed after the change. If it is right there, the cause is in `compose.yml` or in the app. Many apps read a password only the first time they start and keep it in their database after that. A new value in the vault then changes nothing, and you have to change the password in the app as well.

## Change an app that comes with the repo

The apps that come with the repo are in `ansible/stacks/`, and [their list](../ansible/stacks/README.md) says what each one needs. To change one, write only your change in a second file in `config/`, which stays separate when you pull a newer version of the repo. For example, this limits the memory that Dozzle may use on `pinas`:

```yaml
# config/stacks/dozzle/compose.pinas.yml
services:
  dozzle:
    mem_limit: 256m
```

Name the file `compose.override.yml` instead if the change is for every server. Ports are added to the old ones, not replaced: [apps.md](./apps.md#change-a-shipped-stack) shows how to replace them.

To update an app, change the version after `image:` and deploy it. Read the app's release notes first. Nothing updates by itself, and nothing tells you about new versions ([more about updates](./deploy.md#update-an-image)).

A few options need more than the Compose file, because the deploy has to set them inside the app. Those are settings: try `just settings immich`.

## Add a person

Everybody who uses the login page has an entry in the shared vault. The entry by itself opens nothing. A setting then says which apps the person may open.

1. Run `just edit vault --all` and add the person under `vault_users`:

   ```yaml
   vault_users:
     alice:
       password: "a long random password"
       tinyauth_login: true         # may sign in on the login page
       email: alice@example.com     # optional: passed on to the apps
   ```

2. Name the person in `app_users`, in the server's `vars.yml`:

   ```yaml
   app_users:
     "*": [you]          # every app behind the login, also ones you add later
     myapp: [alice]      # only this app
   ```

   Be careful with `"*"`. It includes apps such as Dockge, which can control everything on the server.

3. Deploy the login page:

   ```bash
   just deploy tinyauth --limit pinas
   ```

4. Private names open only on your tailnet, so the person also needs Tailscale. Invite them to your tailnet or share the server with them, in Tailscale's admin console. Sharing one server gives less access. Either way, their device can also reach the server's open ports, such as Gitea's or Immich's, unless you limit it in Tailscale's access rules.

To take access away, remove the name from `app_users` and deploy. To remove a person completely, and to change a password, see [login.md](./login.md#add-a-user-or-change-a-password). Gitea and Immich have accounts of their own. Copyparty, WebDAV clients and the ntfy phone app need [an entry of their own](./login.md#add-a-user-or-change-a-password).

## Check your backups

There are two backups, and both are off until you [switch them on](./backups.md#switch-backups-on):

- **The local backup** runs every day and copies everything on your `fast` and `primary` drives to the drive with the role `backup`. If an app has a database, the backup also gets an export of it, because a copy of a running database's files can be broken.
- **The cloud backup** runs every week and goes to Google Drive or another server. It has the database exports, `/opt/stacks` and Copyparty's settings. It does **not** have your photos and other files until you [add their folders](./backups.md#choose-what-is-backed-up).

An app's data is in the local backup when it is on one of those two drives, as in the example above. If the backup would miss a folder that an app writes to, the deploy stops and names it. You can then move the data, or [leave the folder out](./apps.md#keep-its-data-backed-up) if the app can make it again.

To see whether the backups work, run this on the laptop:

```bash
just backups pinas
```

Each job should say `ok`. [backups.md](./backups.md#check-backup-status) explains the other words. To get a message on your phone when a backup fails, [set up alerts](./alerts.md).

To rebuild a server after a fire or a theft, you need three things that no backup of the server can give you. Keep them somewhere other than the server and the laptop:

- **The vault password**, from `config/.vault-pass`, in your password manager.
- **The password of the backups**, which is `vault_restic_password` in the vault, in your password manager too. Without it, nobody can open a backup.
- **The `config/` folder**, in its private git repository.

### Get one file back

Try this once now, while nothing is wrong. Connect to the server with SSH and make a short name for the backup program, which lasts until you log out:

```bash
alias rp='resticprofile -c /opt/stacks/scripts/profiles.yaml'
```

Each run of the backup saves a snapshot, which is all your files as they were at that moment. Find the file, then restore it into a separate folder:

```bash
rp local.find 'letter.pdf'   # the snapshots that have it, and its full path
rp local.restore latest --include /mnt/primary/shared/files/letter.pdf --target /mnt/primary/restore-scratch
```

`latest` is the newest snapshot. If you deleted or changed the file before that one was made, write the ID of an older snapshot in place of `latest`. `rp local.find` shows the IDs, and `rp local.snapshots` shows their dates. The file is now in `/mnt/primary/restore-scratch/mnt/primary/shared/files/`, because the backup keeps the full path. Move it to where you want it, and delete `restore-scratch`.

If you added the [backups page](./backups.md#add-the-backups-page), you can do the same in a browser. [recover.md](./recover.md) has the steps for everything bigger: a folder, a database, a drive, or the whole server. It also covers files that belong to root and paths with spaces, which need a different command.

## Restart and update the server

Apps start again by themselves after a restart. The exception is apps that keep their data in an [encrypted folder](./encryption.md), if you have any. Those folders are locked after every restart, and their apps wait until you unlock them. You can do that from the laptop, or in a browser at `https://unlock-page.pinas.example.com` if you [added the unlock page](./encryption.md#add-the-unlock-page) ([how to unlock](./encryption.md#unlock-after-a-boot)):

```bash
just unlock pinas   # asks for the passphrase
```

Unlock them before you deploy, too, because a deploy can't start an app whose folder is locked.

The system's packages, such as Docker, Tailscale and the kernel, are upgraded by this command. Pick a quiet time, because an upgrade of Docker restarts the containers:

```bash
just os-upgrade pinas
```

If the kernel or the firmware was upgraded, [restart the server](./deploy.md#upgrade-the-os) afterwards.

## When something breaks

### A deploy failed

Find the first line that starts with `[ERROR]:`. The reason is in it, and Ansible repeats it below, in a block like this one:

```
TASK [stacks : Check the stacks fit together] *********************************
fatal: [pinas]: FAILED! =>
    msg: 'myapp keeps data in /opt/stacks/myapp/data, which goes when the stack is
        removed and is not backed up: write ${FAST}/appdata/myapp (or ${PRIMARY}/appdata/myapp)
        in its place, ...'
```

The first line names the step, `pinas` is the server, and the reason follows `msg:`. For a step that repeats for each app, the line starts with `failed:` and names the app. The later steps did not run on that server. Fix the cause and run the same deploy again.

If the message says that a container could not start, look at the app itself.

### An app doesn't work

On the server, go to the app's folder:

```bash
cd /opt/stacks/myapp
docker compose ps -a              # is it running? -a: also show stopped containers
docker compose logs --tail 50     # its last 50 lines
```

If the log says `permission denied` for the app's data folder, the app runs as a user that doesn't own the folder. [Create the folder with the right owner](./apps.md#keep-its-data-backed-up). If you run Dozzle, it shows the same logs in a browser.

If the app runs but its address doesn't open:

- **No address opens on this device:** check that it is connected to Tailscale.
- **Only a new app doesn't open:** run `just facts myapp`. Its network must be `login-myapp`, or `stacks` for an app with its own login. If it is `myapp_default`, the `networks:` block is missing from its Compose file.
- **No app opens on any device:** the problem is probably Caddy or Tinyauth. Until that is fixed, you can reach an app without them:

```bash
just tunnel pinas dozzle 8080   # on the laptop: the server, the container, and the port inside it
```

It is then at `http://localhost:8080` until you press Ctrl-C.

### You got an alert

Alerts are messages on your phone, sent through [ntfy](https://ntfy.sh). They come from the server itself, for example when a backup failed, a drive is almost full or has errors, or an encrypted folder is still locked. They are off until you [choose where they go](./alerts.md#choose-where-alerts-go). The server sends them itself, so you get none when it is switched off or offline.

### Look the message up

[troubleshooting.md](./troubleshooting.md) lists error messages and alerts, with a link to the page that explains each one. Search it for a few words of your message.

## Where to look for the rest

`just` lists every command. There is one reference page for each part of the system, and the [README](../README.md#docs) lists them. Each shipped app has notes in its own folder, linked from [the list of apps](../ansible/stacks/README.md). When you want to change how the system itself works, start with [changing-the-code.md](./changing-the-code.md).
