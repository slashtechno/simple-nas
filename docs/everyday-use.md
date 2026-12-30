# Everyday use

This is the one page to read from top to bottom, once your server is [set up](./setup.md). It takes less than 10 minutes, and explains how the system works, how to change something and what to do when it breaks. You need to know Linux and Docker Compose a little, but not Ansible.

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

## What a deploy does

`just deploy` starts Ansible, which goes through a list of steps such as "this file has this content" and changes only what is different. You can deploy as often as you like, and again after a deploy failed.

A deploy has three stages:

1. **It checks your files on the laptop.** It reads the Compose file of every app and looks for mistakes, such as a secret that is missing from the vault. Most mistakes stop the deploy here, before anything on the server has changed.
2. **It sets up the server itself**: drives, Docker, Tailscale, encryption and backups. If you switched a part off, the deploy removes the files it had written for it.
3. **It deploys the apps**, in the order of the `stacks` list. For each app, it copies the folder to the server, writes a file named `.env` with the values the app needs, pulls the images and runs `docker compose up -d`.

Because a deploy writes its files again, a change that you make to them on the server is lost at the next deploy. You can try something there first, but then [copy it back to the laptop](./deploy.md#try-a-change-on-the-server).

## Make a change

Everything you change is in a file on the laptop:

| What | Where |
|---|---|
| A setting, such as which apps a server runs | `vars.yml`, opened with `just edit vars --host pinas` ([config.md](./config.md)) |
| A password or token | The vault, opened with `just edit vault --host pinas` ([config.md](./config.md#edit-a-secret)) |
| An app's port, version or address | The app's Compose file ([apps.md](./apps.md#change-a-shipped-stack)) |

After every edit, run the same three commands:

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

## Find a task

| To | Go to |
|---|---|
| Add an app of your own | [apps.md](./apps.md#add-a-stack) |
| Turn on an app that comes with the repo | [The list of apps](../ansible/stacks/README.md#turn-a-stack-on) |
| Update an app, or remove one | [deploy.md](./deploy.md#update-an-image), [deploy.md](./deploy.md#switch-a-part-off) |
| Give an app a private or public address | [web-access.md](./web-access.md#choose-how-to-expose-an-app) |
| Add a person, or change a password | [login.md](./login.md#add-a-user-or-change-a-password) |
| Switch backups on, or see if they work | [backups.md](./backups.md) |
| Get a file back | [recover.md](./recover.md#1-restore-files-or-a-folder) |
| Get alerts on your phone | [alerts.md](./alerts.md) |
| Upgrade the server's system | [deploy.md](./deploy.md#upgrade-the-os) |
| Unlock encrypted folders, which you must do after every restart | [encryption.md](./encryption.md#unlock-after-a-boot) |
| Switch any other part on or off | [config.md](./config.md#the-parts) |

Three commands answer many questions:

```bash
just                   # every command
just settings <word>   # what a setting does, its default and your value
just facts <app>       # an app's addresses and who may open them, its open ports, networks and data folders
```

## Keep three things safe

No backup of the server can give you these, and you can't rebuild it without them. Keep them somewhere other than the server and the laptop:

- **The vault password**, from `config/.vault-pass`, in your password manager.
- **The password of the backups**, `vault_restic_password` in the vault, in your password manager too.
- **The `config/` folder**, in [a private git repository](./config.md#keep-config-in-git).

## When something breaks

If you got an alert, or a message that doesn't say what to do, search [troubleshooting.md](./troubleshooting.md) for a few words of it.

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

If the log says `permission denied` for the app's data folder, the app runs as a user that doesn't own the folder. [Create the folder with the right owner](./apps.md#keep-its-data-backed-up). If the app says that a password is wrong, [follow the secret](./apps.md#follow-a-secret-into-a-container). If you run Dozzle, it shows the same logs in a browser.

If the app runs but its address doesn't open:

- **No address opens on this device:** check that it is connected to Tailscale.
- **Only a new app doesn't open:** run `just facts myapp`. Its network must be `login-myapp`, or `stacks` for an app with its own login. If it is `myapp_default`, the `networks:` block is missing from its Compose file.
- **No app opens on any device:** the problem is probably Caddy or Tinyauth. Until that is fixed, you can reach an app without them:

```bash
just tunnel pinas dozzle 8080   # on the laptop: the server, the container, and the port inside it
```

It is then at `http://localhost:8080` until you press Ctrl-C.
