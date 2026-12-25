# Changing the code

This page is for changing the repo's own code: the steps of a deploy, the Python filters and the parts of the server. It explains the Ansible that you meet there. To use the system, [everyday-use.md](./everyday-use.md) is enough, and [apps.md](./apps.md) covers adding and changing apps.

## Ansible's vocabulary

- A **task** is one step, such as "this file has this content".
- A **role** is a folder of tasks for one part of the server, such as `backup`.
- A **playbook** lists what to run and in which order. Ours is `ansible/site.yml`.
- A **tag** is a name for a group of tasks. `just deploy backup` runs only the tasks with the tag `backup`. Tasks with the tag `always` run in every deploy.
- A **handler** is a task that runs later, and only if another task changed something. For example, one restarts a service when its config file changed.
- A **template** is a text file with gaps that Ansible fills in. Its name ends in `.j2`, and `{{ timezone }}` in it is replaced by the value of `timezone`. The language inside the braces is called Jinja.
- A **filter** is a Python function, written with the value first. `{{ drives | mounts_by_role }}` calls `mounts_by_role(drives)` and is replaced by the result. Extra arguments go in brackets: `{{ x | f(y) }}` is `f(x, y)`.

Our filters are in `ansible/filter_plugins/`. Ansible loads that folder when it starts, because `ansible.cfg` names it, and no line of ours runs those files directly. The `FilterModule` class at the end of each file lists the functions to offer. A filter that you can't find there, such as `default`, is built into Jinja or Ansible.

## The Python files

All of them run on the laptop, during the deploy.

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
    rest["What the backup leaves out,<br/>login rules, Caddy's networks"]
    env --> up
    copy --> up
  end
  envpy --> env
  compose -- "copied unchanged" --> copy
  composepy --> rest
```

- **`env.py`** prepares the values for each app's `.env`. Compose on the server uses that file to fill in the `${...}` in `compose.yml`.
- **`compose.py`** runs `docker compose config` on each app's Compose files and reads the result, so that nothing in them has to be written a second time in a setting. From the volumes, it finds the folders that the backup must cover or leave out. From the labels, it finds which addresses are behind the login, and Tinyauth's rules are made from that.
- **`derived.py`** reshapes lists from your settings, such as the drives and the users.

`just facts myapp` prints what they find for one app: its web names and who may open them, its networks, ports and data folders, and the names in its `.env`. It connects to no server and shows no secret.

You can try a function without a deploy. Run this in the `ansible/` folder:

```bash
python3 -c "from filter_plugins.derived import *; print(zones_of(['example.com'], 'git.example.com'))"
```

## What a deploy does

`ansible/site.yml` runs these in order, on every server:

1. **The checks**, in `check_settings.yml`. They run on the laptop and stop the deploy before the server changes. `read_compose.yml` in the `stacks` role reads all the Compose files here and keeps the result in the variable `stack_compose`, which later steps use. A few checks run later, just before the part they concern. `just check-config` runs all the checks that don't need the server.
2. **The parts of the server:** `storage`, `base`, `pi`, `zram`, `tailscale`, `encryption`, `connectivity_watchdog` and `backup`. Each is a role with a tag of the same name. If you switched a part off, its files are removed ([exceptions](./deploy.md#switch-a-part-off)).
3. **The apps**, in the role `stacks`. Its `main.yml` first removes the apps that you took out of `stacks`, unless you deploy a single app by name. Then it runs `stack.yml` once for each app in the list. [The files a stack can hold](./apps.md#the-files-a-stack-can-hold) has the steps in `stack.yml`.

## Trace a value

To see where a value is set and where it is used, search for its name:

```bash
grep -rn stack_secret_env ansible/
```

As an example, this is how a secret gets [from the vault into an app's `.env`](./everyday-use.md#follow-a-secret-into-a-container):

1. The task "Write the {{ stack }} .env", in `ansible/roles/stacks/tasks/stack.yml`, fills in the template `env.j2`.
2. The template prints each entry of the variable `stack_secret_env`, which is defined in `ansible/roles/stacks/vars/main.yml`.
3. That variable uses the filter `stack_secrets` from `env.py`. For the app `myapp`, it finds the vault entries that start with `vault_myapp_`, removes `vault_` and puts the rest in capitals. The variable then leaves out the names that the app's Compose files never mention.

The [networks of the apps](./everyday-use.md#choose-ports-names-and-networks) work in a similar way. The filter `login_networks` in `compose.py` collects every network whose name starts with `login-`. The variable `caddy_login_networks` holds that list, a task in the `stacks` role creates the networks, and `compose.lists.yml.j2` in `ansible/stacks/caddy/` makes Caddy join them.

## Where the code is

| In `ansible/` | What is there |
|---|---|
| `site.yml` | The order of a deploy |
| `check_settings.yml` | The checks at the start of a deploy |
| `stacks/<app>/` | The apps that come with this repo |
| `roles/stacks/` | The steps that deploy an app |
| `roles/<part>/tasks/` | The steps for one part of the server |
| `roles/<part>/files/` | The scripts and systemd units a deploy copies to the server as they are |
| `roles/<part>/templates/` | The files a deploy fills in first |
| `roles/<part>/defaults/` | The settings of that part, each with a comment |
| `roles/<part>/vars/` | Values calculated from the settings |
| `filter_plugins/` | [The Python files](#the-python-files) |
| `tools/` | The scripts behind some `just` commands |
| `tests/` | What `just check` runs besides the style checks |

## Add an Ansible role

A role sets up something on the server itself, such as a package or a timer. Copy `ansible/roles/zram/`, which is a small one:

- `defaults/main.yml` has the switch, `<name>_enabled: false`, with a comment that says what it does.
- `tasks/install.yml` sets the part up.
- `tasks/remove.yml` removes the files that `install.yml` wrote.
- `tasks/main.yml` runs the first when the switch is on, and the second when it is off. The second also runs on servers that never had the part, and must change nothing there.

Then add the role to `ansible/site.yml`, with its name as the tag, and its switch to the table in [config.md](./config.md#the-parts).

If the role needs a value calculated from settings, put it in `vars/main.yml` as one `{{ }}` expression. If that takes a loop, write a Python function in `ansible/filter_plugins/derived.py` instead, and use it as a [filter](#ansibles-vocabulary).

## Check a change

After changing the repo's code, run `just check`, which GitHub also runs on every push. It checks the code and the docs, and tests them with example settings. The comments in the `justfile` explain each step. To check your own settings and apps, use [`just check-config`](./deploy.md#preview-a-deploy).
