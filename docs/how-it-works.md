# How it works

This page follows a change from a file on your laptop to a running container. It assumes you know Linux and Docker, but not Ansible. You can [add or change an app](./apps.md) without reading it; come here when a deploy does something you did not expect, or when you want to change the repo itself.

## The idea

You edit files on your laptop and run `just deploy`. That starts Ansible, a program that connects to each server over SSH and brings it in line with your files. If something is already correct, Ansible leaves it alone, so you can deploy as often as you like.

```mermaid
flowchart TB
  subgraph laptop ["Your laptop, during a deploy"]
    vars["vars.yml and vault.yml<br/>your settings and secrets"]
    compose["compose.yml<br/>one per app"]
    envpy["env.py<br/>picks the values this app needs"]
    composepy["compose.py<br/>reads volumes, labels and networks"]
    vars --> envpy
    compose --> envpy
    compose --> composepy
  end
  subgraph server ["The server"]
    env[".env"]
    copy["compose.yml"]
    up["docker compose up -d"]
    rest["Backup folder list, login rules,<br/>Caddy's networks"]
    env --> up
    copy --> up
  end
  envpy --> env
  compose -- "copied unchanged" --> copy
  composepy --> rest
```

The two Python files do different jobs:

- **`env.py`** prepares the values for each app's `.env`. Compose then uses that file to fill in the `${...}` in `compose.yml`.
- **`compose.py`** reads your Compose files so you don't have to repeat yourself. When you add a volume to an app, the backup learns about the folder from there. When you put an app behind the login, Tinyauth gets its rule from there too.

The Python runs on your laptop. On the server, each app is an ordinary Compose project in `/opt/stacks/<app>`, and you can run `docker compose` there yourself.

## Ansible's vocabulary

- A **task** is one step, such as "this file has this content".
- A **role** is a folder of tasks for one part of the server, such as `backup`.
- A **playbook** lists what to run and in which order. Ours is `ansible/site.yml`.
- A **template** is a text file with gaps that Ansible fills in. Its name ends in `.j2`, and `{{ timezone }}` in it is replaced by the value of `timezone`.
- A **filter** is a Python function, written with the value first. `{{ drives | mounts_by_role }}` calls `mounts_by_role(drives)` and is replaced by the result. Extra arguments go in brackets: `{{ x | f(y) }}` is `f(x, y)`.

A filter's name is never imported where it is used. Ours are ordinary functions in `ansible/filter_plugins/`: `mounts_by_role` is a `def` in `worked_out.py`. Ansible loads that folder when it starts, because `ansible.cfg` names it, and the `FilterModule` class at the end of each file lists the functions that templates may use. A name you can't find there, such as `default` or `join`, is built into Jinja or Ansible.

## What a deploy does

1. **It checks your files, on the laptop.** `docker compose config` reads every app's Compose files, and `compose.py` looks for mistakes such as a login that an open port would bypass. Most mistakes stop the deploy here, before the server changes. A few checks run later, just before the part they concern. `just check-config` runs all of them without touching the server.
2. **It sets up the server itself:** `storage`, `base`, `pi`, `zram`, `tailscale`, `encryption`, `connectivity_watchdog` and `backup`, in that order. If you switched a part off, its files are removed ([exceptions](./deploy.md#switch-a-part-off)).
3. **It deploys the apps.** Apps you took out of `stacks` are removed first. Then, for each app in the list, it copies the folder, writes `.env`, pulls the images and runs `docker compose up -d`. If you deploy a single app by name, nothing is removed.

## How a password reaches a container

Say `myapp` needs a database password. You write it once, in the vault, and it passes through these places:

| Where | What it looks like |
|---|---|
| The vault on your laptop | `vault_myapp_password: hunter2` |
| `/opt/stacks/myapp/.env` on the server | `MYAPP_PASSWORD=hunter2` |
| `compose.yml` | `DB_PASSWORD: ${MYAPP_PASSWORD}` |
| Inside the container | `DB_PASSWORD=hunter2` |

Compose handles the last two steps. Ours is the first one, from the vault to `.env`:

1. The task "Write the myapp .env", in `ansible/roles/stacks/tasks/stack.yml`, fills in the template `env.j2`.
2. The template prints each entry of the variable `stack_secret_env`, which is defined in `ansible/roles/stacks/vars/main.yml`.
3. That variable uses the filter `stack_secrets` from `env.py`. It finds the vault entries that start with `vault_myapp_`, removes `vault_` and puts the rest in capitals. Secrets that the app's Compose files never mention are left out.

No line runs `env.py` directly: it is loaded [like every other filter file](#ansibles-vocabulary).

To trace any other value, search for its name. The results show where it is set and where it is used:

```bash
grep -rn stack_secret_env ansible/
```

## How the apps are networked

There are several Docker networks. Which one an app joins depends on who checks the password.

```mermaid
flowchart LR
  caddy["Caddy"]
  subgraph n1 ["network login-dozzle"]
    dozzle["Dozzle"]
  end
  subgraph n2 ["network login-glances"]
    glances["Glances"]
  end
  subgraph n3 ["network stacks"]
    tinyauth["Tinyauth"]
    gitea["Gitea"]
    immich["Immich"]
    ntfy["ntfy"]
    tunnel["Cloudflare tunnel"]
  end
  caddy --- dozzle
  caddy --- glances
  caddy --- n3
```

- **An app that relies on Tinyauth alone has a network to itself,** called `login-<app>`, and Caddy is the only other container on it. Such an app believes whatever user name Caddy sends. If another container could reach it, that container could claim to be you.
- **Apps that check their own logins share one network,** called `stacks`, with Tinyauth and the Cloudflare tunnel. They can reach each other: the Gitea runner finds Gitea this way.

Caddy joins all of these networks. A deploy creates them and gives Caddy the list. There are a few special cases: Garage and Tinyauth also have a private network for their own containers, Homebridge uses the server's network directly, and `tinyauth-apps` is there for apps you start by hand or in Dockge.

More on [how the login works](./login.md#how-it-works) and [how a browser reaches an app](./web-access.md#how-it-works).

## See what a deploy would do

None of these commands changes a server:

```bash
just facts dozzle                    # an app's web names, who may open them, its ports, networks and data folders
just settings backup                 # every setting with "backup" in its name, with its default and your value
just check-config                    # look for mistakes in your settings and Compose files
just preview dozzle --limit pinas    # the lines a deploy would change on pinas
```

A preview says that `.env` would change but hides the contents, because it holds secrets. `just facts` shows only the names in it.

When an app gets a wrong value, look at `/opt/stacks/<app>/.env` on the server. If the value is wrong there, the cause is in your settings or in Ansible. If it is right there, look at `compose.yml` or the app.

## When a deploy fails

Ansible prints the name of the task that failed, and the reason after `msg:`. Everything before that task is done, and nothing after it has run on that server. Fix the cause and deploy again.

## Where the code is

| In `ansible/` | What is there |
|---|---|
| `site.yml` | The order of a deploy |
| `stacks/<app>/` | The apps that come with this repo |
| `roles/stacks/` | The steps that deploy an app |
| `roles/<part>/tasks/` | The steps for one part of the server |
| `roles/<part>/defaults/` | The settings of that part, each with a comment |
| `roles/<part>/vars/` | Values calculated from the settings |
| `filter_plugins/` | The Python: `env.py`, `compose.py`, and `worked_out.py`, which reshapes lists such as your drives and users |
| `tools/` | The scripts behind some `just` commands |
