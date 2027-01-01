# Changing the code

How the repo's own code works, for when you want to change it. You don't need this page to use the system ([everyday-use.md](./everyday-use.md)) or to add and change apps ([apps.md](./apps.md)), unless an app needs [steps that Compose can't do](#the-files-a-stack-can-hold).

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

## Ansible's vocabulary

- A **task** is one step, such as "this file has this content".
- A **role** is a folder of tasks for one part of the server, such as `backup`.
- A **playbook** lists what to run and in which order. Ours is `ansible/site.yml`.
- A **tag** is a name for a group of tasks. `just deploy backup` runs only the tasks with the tag `backup`. Tasks with the tag `always` run in every deploy.
- A **handler** is a task that runs later, and only if another task changed something. One restarts a service when its config file changed, for example.
- A **template** is a text file with gaps that Ansible fills in. Its name ends in `.j2`, and `{{ timezone }}` in it is replaced by the value of `timezone`. The language inside the braces is called Jinja.
- A **filter** is a Python function, written with the value first. `{{ drives | mounts_by_role }}` calls `mounts_by_role(drives)` and is replaced by the result. Extra arguments go in brackets: `{{ x | f(y) }}` is `f(x, y)`.

## The Python files

Our filters are in `ansible/filter_plugins/` and run on the laptop, during the deploy. `ansible.cfg` names that folder, so Ansible loads it when it starts. The `FilterModule` class at the end of each file lists the functions it offers. A filter that you can't find there, such as `default`, is built into Jinja or Ansible.

- **`env.py`** picks the values for each app's `.env` from your settings and the vault. Compose on the server uses that file to fill in the `${...}` in `compose.yml`, which is copied unchanged.
- **`compose.py`** runs `docker compose config` on each app's Compose files and reads the result, so that nothing in them has to be written a second time in a setting. The volumes show which folders the backup must cover or leave out. The labels and networks show which addresses are behind the login, which gives Tinyauth's rules and the networks Caddy joins.
- **`derived.py`** reshapes lists from your settings, such as the drives and the users.

`just facts myapp` prints what they find for one app. It connects to no server and shows no secret.

You can try a function without a deploy. Run this in the `ansible/` folder:

```bash
python3 -c "from filter_plugins.derived import *; print(zones_of(['example.com'], 'git.example.com'))"
```

## What a deploy does

The [three stages](./everyday-use.md#what-a-deploy-does) of a deploy are in `ansible/site.yml`:

1. **The checks**, in `check_settings.yml`. Here, `read_compose.yml` in the `stacks` role reads all the Compose files into the variable `stack_compose`, which later steps use. A few checks run later, just before the part they concern. `just check-config` runs all the checks that don't need the server.
2. **The parts of the server**, such as `storage` and `backup`. Each is a role with a tag of the same name. The role of a part that is switched off [removes its files](./deploy.md#switch-a-part-off).
3. **The apps**, in the role `stacks`. Its `main.yml` first removes the apps that you took out of `stacks`, unless you deploy a single app by name. Then it runs `stack.yml` once for each app in the list ([its steps](#the-files-a-stack-can-hold)).

## The files a stack can hold

Only `compose.yml` is required. For steps that Compose can't do, a folder can also have files with [Ansible tasks](#ansibles-vocabulary), such as `before.yml`. `ansible/roles/stacks/tasks/stack.yml` handles them in this order:

| File | What the deploy does with it |
|---|---|
| `check.yml` | Runs it first, to check settings. `just check-config` runs it too, on the laptop. |
| `before.yml` | Runs its tasks before the app starts, for example to create a folder. `stack_dest` is the app's folder on the server, and `stack_src` the one on the laptop. |
| Other files and folders | Copies them as they are, such as a `Dockerfile` or a config file. It skips `README.md`, `tasks/` and templates (`*.j2`), which `before.yml` can use. |
| `compose.lists.yml.j2` | [Adds a line for each item of a list](#repeat-lines-for-a-list) to `compose.yml`. |
| `.env` | Writes it, from your settings and the vault. Don't make one yourself: the deploy stops if there is one. |
| `dump.sh` | Copies it. The backup runs it on the server, before every run. |
| | Starts the app with `docker compose up -d`. |
| `setup.yml` | Runs its tasks after the start, for example to change settings through the app's API. |
| `remove.yml` | Runs when you take the app out of `stacks`, to clean up things outside its folder. Keep the folder on the laptop until that deploy is done. |

A file that you delete or rename on the laptop stays in `/opt/stacks/<name>` on the server. Delete it there too. Compose files and `dump.sh` are the exception: the deploy removes those itself.

Read an app's folder before you use one that somebody else wrote. Its `before.yml`, `setup.yml` and `remove.yml` run as root on your server, and its `*.j2` files can read your vault.

To keep all your apps in a repository of their own, set `stacks_owner_dir` in `config/group_vars/all/vars.yml` to its folder on the laptop.

### Repeat lines for a list

Compose can fill in a value, but it can't repeat a line for each item of a list in `vars.yml`. For that, put a `compose.lists.yml.j2` beside `compose.yml`. This example adds a volume for each folder in a list:

```yaml
# the server's vars.yml
myapp_folders: [photos, music]
```

```yaml
# config/stacks/myapp/compose.lists.yml.j2
services:
  myapp:
    volumes:
{% for name in myapp_folders %}
      - ${FAST}/{{ name }}:/data/{{ name }}
{% endfor %}
```

It adds to `compose.yml` and doesn't replace it. The deploy writes the result to `compose.lists.yml` on the server, and Compose merges the files in this order, where a later one wins: `compose.yml`, `compose.lists.yml`, `compose.override.yml`, `compose.<host>.yml`. Write secrets as `${MYAPP_PASSWORD}` here too, never as `{{ vault_... }}`, because everyone on the server can read this file.

### Build from a private repository

Use a token that can only read the repositories your apps are built from. On GitHub, that is a fine-grained token with read-only access to "Contents". Add it to the vault as `vault_myapp_repo_token`, and use it in two files in the app's folder:

```yaml
# before.yml: fetch the code
- name: Fetch myapp's code
  ansible.builtin.git:
    repo: "https://{{ vault_myapp_repo_token }}@github.com/you/myapp"
    dest: "{{ stack_dest }}/src"
    version: <commit>
  no_log: true   # an error could print the token; to see git's message, run the clone by hand
```

```yaml
# compose.yml: build the image from it
services:
  myapp:
    build: ./src
```

Git saves the token in `/opt/stacks/myapp/src/.git/config`, where every user of the server can read it. Don't put the token in the address under `build:`, because an error while building could print it.

## Trace a value

To see where a value is set and used, search for its name, such as `grep -rn stack_secret_env ansible/`. As an example, this is how a secret gets [from the vault into an app's `.env`](./apps.md#follow-a-secret-into-a-container):

1. The task "Write the {{ stack }} .env", in `ansible/roles/stacks/tasks/stack.yml`, fills in the template `env.j2`.
2. The template prints each entry of the variable `stack_secret_env`, which is defined in `ansible/roles/stacks/vars/main.yml`.
3. That variable uses the filter `stack_secrets` from `env.py`. For the app `myapp`, it finds the vault entries that start with `vault_myapp_`, removes `vault_` and puts the rest in capitals. The variable then leaves out the names that the app's Compose files never mention.

The app's settings from `vars.yml` take the same path, through `stack_setting_env` and the filter `stack_settings`.

## Add an Ansible role

A role sets up something on the server itself, such as a package or a timer. Copy `ansible/roles/zram/`, which is a small one:

- `defaults/main.yml` has the switch, `<name>_enabled: false`, with a comment that says what it does.
- `tasks/install.yml` sets the part up.
- `tasks/remove.yml` removes the files that `install.yml` wrote.
- `tasks/main.yml` runs the first when the switch is on, and the second when it is off. The second also runs on servers that never had the part, and must change nothing there.

Then add the role to `ansible/site.yml`, with its name as the tag, and its switch to the table in [config.md](./config.md#the-parts).

If the role needs a value calculated from settings, put it in `vars/main.yml` as one `{{ }}` expression. If that takes a loop, write a Python function in `ansible/filter_plugins/derived.py` instead, and use it as a [filter](#ansibles-vocabulary).

## Check a change

Run `just check`, which GitHub also runs on every push. It checks the code and the docs, and tests them with example settings. The comments in the `justfile` explain each step. Your own settings and apps have [`just check-config`](./deploy.md#preview-a-deploy).
