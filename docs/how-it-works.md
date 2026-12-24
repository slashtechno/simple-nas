# How it works

What happens between editing a file on the laptop and a container running on the host. For someone who knows Linux and Docker, but not Ansible. You need none of it to [add or change an app](./apps.md); it is for when you want to know why something happened, or change how the repo itself works.

## The idea

**You edit files on the laptop. `just deploy` makes the host match them.** Ansible does it over SSH, one step at a time, and skips each step that is already true. Nothing of Ansible stays running on the host.

```mermaid
flowchart LR
  compose["compose.yml: one app"] -- copied as it is --> hc["compose.yml"]
  vars["vars.yml: hosts, people, drives"] --> ansible{{Ansible}}
  vault["vault.yml: secrets"] --> ansible
  ansible --> env[".env"]
  subgraph host ["/opt/stacks/myapp on the host"]
    env --> up["docker compose up -d"]
    hc --> up
  end
```

On the host, each app is an ordinary Compose project. Ansible and Compose meet in one file, `.env`: Ansible writes it, Compose reads it.

## Six words

| Word | Is | Like |
|---|---|---|
| **Playbook** | the list of what to do, `ansible/site.yml` | a script's `main` |
| **Task** | one step: "this file has this content" | one command that is safe to repeat |
| **Role** | a folder of tasks for one part, such as `backup` | a module |
| **Variable** | a named value, from `vars.yml`, the vault or a role's defaults | a variable, worked out each time it is read |
| **Template** | a file with blanks, ending in `.j2` (Jinja) | an f-string |
| **Filter** | a Python function called inside `{{ }}` | a shell pipe: `{{ x \| f }}` is `f(x)` |

## What a deploy does

`ansible/site.yml`, on every host:

1. **Check, on the laptop.** Reads the settings, and every app's Compose files with `docker compose config`. Most mistakes stop the deploy here, before any change. A few are found later, just before the part they belong to; `just check-config` finds those on the laptop too.
2. **Host roles,** in this order: `storage`, `base`, `pi`, `zram`, `tailscale`, `encryption`, `connectivity_watchdog`, `backup`. On, a role sets its part up; off, it removes the files it wrote ([exceptions](./deploy.md#switch-a-part-off)).
3. **Apps.** Removes those taken out of `stacks` (not when you deploy one app by name), then deploys the rest in list order: copy the folder, write `.env`, pull the images, `docker compose up -d`.

Step 1 is why nothing about an app is written twice. A volume in its `compose.yml` tells Docker what to mount and the backup what to copy; a label gives Caddy the web name and Tinyauth the page to guard.

## Follow one value

A password, from the vault to the container:

| Where | What it looks like |
|---|---|
| the vault, on the laptop | `vault_myapp_password: hunter2` |
| `/opt/stacks/myapp/.env` | `MYAPP_PASSWORD=hunter2` |
| `compose.yml` | `DB_PASSWORD: ${MYAPP_PASSWORD}` |
| inside the container | `DB_PASSWORD=hunter2` |

The code between the first two rows:

1. `ansible/roles/stacks/tasks/stack.yml` has the task "Write the myapp .env", which fills in the template `env.j2`.
2. The template loops over the variable `stack_secret_env`, defined in `ansible/roles/stacks/vars/main.yml`.
3. That variable calls the filter `stack_secrets`, in `ansible/filter_plugins/env.py`: it takes the names that start with `vault_myapp_`, drops `vault_` and writes the rest in capitals. Only the names the app's Compose files use as `${...}` are kept.

No file says "run `env.py`". Ansible loads every file in `filter_plugins/` when it starts, and the class `FilterModule` at the end of each lists its functions. One runs, on the laptop, when a template or a variable that uses it is read. The host gets only the finished `.env`.

**To trace any other name, search `ansible/` for it.** You find where it is set and where it is used:

```bash
grep -rn stack_secret_env ansible/
```

## Look inside

None of these changes a host:

```bash
just facts dozzle                    # what the deploy read about an app: web names, who may open them, ports, data folders
just settings backup                 # each setting with "backup" in its name: what it does, its default, your value
just check-config                    # every check a deploy makes of your settings and Compose files
just preview dozzle --limit pinas    # the lines a deploy would change; of .env, only that it changed
```

`just facts` prints the names in `.env`, never the values. Read those on the host, in `/opt/stacks/<app>/.env`: they split a problem in two. A wrong value there comes from the settings or from Ansible; a right one means the fault is in `compose.yml` or the app.

## Read an error

Ansible prints the task that failed, then the reason under `msg:`. Tasks before it are done, tasks after it did not run. Fix the cause and deploy again: what is already done is skipped.

## Find the code

| In `ansible/` | Holds |
|---|---|
| `site.yml` | the order of a deploy |
| `stacks/<app>/` | the shipped apps |
| `roles/<part>/tasks/` | the steps for one part of the host; `roles/stacks/` deploys the apps |
| `roles/<part>/defaults/` | its settings, each with a comment |
| `roles/<part>/vars/` | values worked out from the settings |
| `filter_plugins/` | the Python: `compose.py` reads Compose files, `env.py` makes `.env` values, `worked_out.py` turns lists of settings into other lists |
| `tools/` | the scripts behind some `just` commands |
