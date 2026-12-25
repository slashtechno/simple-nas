# Config

`config/` is the folder on the laptop that holds everything about your hosts: the inventory, your settings, the secrets and your own stacks. Needs: `uv` for `just edit`.

## How it works

The repo holds the code and every default; `config/` holds only your values, and the repo's git ignores it. `just setup <host>` creates it from `config.example/`.

There are two places to look. Everything about one app (port, version, limits, data folder, web name, its own options) is in its [Compose file](./apps.md#change-a-shipped-stack). What spans apps or hosts (drives, people, which stacks run, folders, tunnel hostnames, backups, host parts) is a setting in `vars.yml`.

A setting's default and comment are in `ansible/roles/<role>/defaults/main.yml`; those the stacks read are in `ansible/roles/stacks/defaults/main/`. You never edit those files. A value in a host's `vars.yml` beats the shared `vars.yml`, which beats the default.

Secrets are in vault files: one shared, one per host, all encrypted with the password in `config/.vault-pass`. That file stays on your laptops and in your password manager, never in git.

`config/` is its own private git repository: that is its copy off the laptop, its history, and how a second laptop gets it.

## Find or change a setting

| File | Holds |
|---|---|
| `config/inventory.yml` | The hosts: a nickname each, and how to SSH in |
| `config/group_vars/all/vars.yml` | Your values for every host |
| `config/host_vars/<host>/vars.yml` | One host's values: `stacks`, `drives`, the switches |
| `config/group_vars/all/vault.yml` | Secrets every host shares |
| `config/host_vars/<host>/vault.yml` | One host's secrets |
| `config/stacks/<name>/` | Your own stacks, and your Compose files for shipped ones ([apps.md](./apps.md)) |

A host's nickname in the inventory is not a DNS name; it names its `host_vars/<nickname>/` folder and is what `--limit` and `just <command> <host>` take.

```bash
just settings                 # every setting: its comment, its default and where you override it
just settings copyparty       # only the settings with "copyparty" in their name
just edit vars --all          # open the shared vars.yml in your editor
just edit vars --host pinas   # open one host's vars.yml
```

A deploy, a preview and `just check-config` print a `WARNING` for a setting no role or stack reads, such as a misspelt one, and go on; `just check` fails on it.

`just edit` asks for what you leave out and opens `$VISUAL` or `$EDITOR` (`--editor <command>` names another); `just setup <host>` creates a missing file. A `CAUTION:` in a setting's comment says what changing the value later does. To apply a change, [deploy](./deploy.md).

## Edit a secret

```bash
just edit vault --all          # the shared vault
just edit vault --host pinas   # one host's vault
```

The vault is encrypted again when the editor closes. The comments in `config.example/`'s vaults say what each secret is for.

- Every name that signs in to Tinyauth, Copyparty or ntfy, with its password or token, is an entry of `vault_users` ([login.md](./login.md#add-a-user-or-change-a-password)). Any other app's secrets are `vault_<app>_<what>`, a login's two names together: `vault_<app>_user` and `vault_<app>_password`. They reach that app, and no other, as `${<APP>_<WHAT>}` ([apps.md](./apps.md#what-a-compose-file-can-use)).
- Names are flat (`vault_gitea_oidc_secret`, not a nested `vault_gitea`): Ansible replaces a dictionary whole and never merges two.
- A name in both vaults takes the host's value, so move a secret between vaults; do not copy it.
- `just setup <host>` adds missing random secrets and never changes an existing one.
- Every deploy stops while a secret is still an example's `change-me-…` value: this repo, and so each example, is public.

Without `just edit`, in `ansible/`, whose `ansible.cfg` names the vault password file:

```bash
ansible-vault edit ../config/group_vars/all/vault.yml   # opens $EDITOR; `view` in place of `edit` prints it
head -1 ../config/group_vars/all/vault.yml   # must print $ANSIBLE_VAULT...: an unencrypted vault still deploys, its secrets in plain text on the laptop
```

## Keep `config/` in git

Vault files stay encrypted in git. Keep the remote somewhere other than the hosts it configures: a Gitea on the NAS is lost with the NAS.

```bash
cd config && git init -b main                                        # from the repo root; -b main: name the first branch
cp ../config.example/.gitignore ../config.example/.gitattributes .   # leave out .vault-pass
git add -A && git commit -m config                                   # -A: every file not ignored
git remote add origin <private repo URL> && git push -u origin main  # -u: later pushes need no arguments
```

After a change, commit and push it; on another laptop, `git pull` before a deploy, or the deploy puts its older settings back on the hosts.

To see vault changes decrypted in `git diff` and `git log -p`, run once per laptop the command in the comment at the top of `config/.gitattributes`.

## Set up a second laptop

1. Clone the repo, install the tools ([setup.md](./setup.md#1-install-the-tools-on-the-laptop)) and run `just deps`.
2. Clone `config/` and put the vault password from your password manager in it:

   ```bash
   git clone <config repo URL> config   # in the repo root
   chmod 600 config/.vault-pass         # after pasting the password into it; 600: only you can read it
   ```
