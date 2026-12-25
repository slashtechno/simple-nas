# Config

`config/` is the folder on your laptop that holds everything about your servers: their addresses, your settings, your secrets and your own apps. Needs: `uv`, for `just edit`.

## How it works

The repo holds the code and the default settings. `config/` holds only your own values. `just setup <host>` creates it. The repo's git ignores it, so keep it in a [private git repository](#keep-config-in-git) of its own.

An app's port, version, memory limit and web name are in its [Compose file](./apps.md#change-a-shipped-stack). Almost everything else is a setting in a `vars.yml` file: your drives, who may open what, which apps run, when backups run.

You can write a setting for every server or for one. If you do both, the value for the one server wins. A setting that you don't write keeps its default.

Passwords and tokens go in vault files, which are encrypted with the password in `config/.vault-pass`. Keep that password in your password manager and on your laptops, never in git.

## Find or change a setting

| File | What it holds |
|---|---|
| `config/inventory.yml` | Your servers: a nickname for each, and how to SSH in |
| `config/group_vars/all/vars.yml` | Settings for every server |
| `config/host_vars/<host>/vars.yml` | Settings for one server, such as its `stacks` and `drives` |
| `config/group_vars/all/vault.yml` | Secrets for every server |
| `config/host_vars/<host>/vault.yml` | Secrets for one server |
| `config/stacks/<name>/` | Your own apps, and your changes to those that come with the repo ([apps.md](./apps.md)) |

`<host>` is the server's nickname in the inventory.

```bash
just settings                 # every setting: what it does, its default and your own value
just settings copyparty       # only settings with "copyparty" in their name
just edit vars --all          # open the settings for every server
just edit vars --host pinas   # open the settings of one server
```

`just edit` uses the editor in `$VISUAL` or `$EDITOR`, or lets you pick one. After a change, [deploy](./deploy.md) to apply it.

If you misspell a setting, a deploy prints a `WARNING` with its name and carries on without it. `just check-config` prints the same warning.

## Edit a secret

```bash
just edit vault --all          # secrets for every server
just edit vault --host pinas   # secrets for one server
```

The file is decrypted while your editor is open and encrypted again when you close it. The comments in `config.example/`'s vault files say what each secret is for.

- **People and their passwords** are all in one entry, `vault_users` ([login.md](./login.md#add-a-user-or-change-a-password)).
- **An app's secret** is named `vault_<app>_<what>`, such as `vault_myapp_password`. Only that app can use it, as `${MYAPP_PASSWORD}` in its Compose file ([apps.md](./apps.md#what-a-compose-file-can-use)). Write each secret on its own line, not grouped under one `vault_myapp`.
- **To share a secret between servers**, move it from the server's vault to the shared one. If it is in both, the server's own value is used.

`just setup <host>` adds random values for secrets that are missing and never changes one you have. A deploy stops while a secret still holds a `change-me-…` example, because anyone can read the examples in this repo.

The first line of a vault file must start with `$ANSIBLE_VAULT`. If it doesn't, the file is not encrypted. To encrypt it, run this in the `ansible/` folder:

```bash
ansible-vault encrypt ../config/group_vars/all/vault.yml
```

## Keep `config/` in git

This gives you a copy outside the laptop and a history of your changes. The vault files stay encrypted in git. Don't host this repository on one of the servers it configures, because you would lose both together.

```bash
cd config && git init -b main                                        # from the repo root; -b: the branch's name
cp ../config.example/.gitignore ../config.example/.gitattributes .   # .gitignore keeps .vault-pass out of git
git add -A && git commit -m config                                   # -A: every file that is not ignored
git remote add origin <private repo URL> && git push -u origin main  # -u: later, git push is enough
```

Commit and push after each change. If you use two laptops, run `git pull` before you deploy. Otherwise the deploy puts older settings back on the servers.

`git diff` shows changes to a vault file as encrypted text. To see them decrypted, run the command in the comment at the top of `config/.gitattributes` once on each laptop.

## Set up a second laptop

1. [Install the tools](./setup.md#1-install-the-tools-on-the-laptop), clone this repo and run `just deps`.
2. Clone `config/` into the repo's folder, then create `config/.vault-pass` with the vault password from your password manager:

   ```bash
   git clone <config repo URL> config
   chmod 600 config/.vault-pass         # after you created it; 600: only you can read it
   ```

3. From the first laptop, [add the new one's SSH key](./host.md#add-an-ssh-key) to your servers.
