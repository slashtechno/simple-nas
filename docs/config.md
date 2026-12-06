# Config

`config/` is the folder on the laptop that holds everything about your hosts: the inventory, your settings, the secrets and your own stacks. Settings: `just settings`. Needs: `uv` for `just edit`.

## How it works

The repo holds the code and every default; `config/` holds only your values, and the repo's git ignores it. `config.example/` has the same shape, and `just setup <host>` creates `config/` from it.

A setting's default and its comment are in `ansible/roles/<role>/defaults/main.yml`; a shipped stack's are its section of `ansible/roles/stacks/defaults/main.yml`. You never edit those files. A value in a host's `vars.yml` beats the shared `vars.yml`, which beats the default.

Secrets are in two kinds of vault file, encrypted with one password, `config/.vault-pass`. That file stays on your laptops and in your password manager: neither the sync nor git carries it.

`just sync` keeps `config/` the same on every laptop by storing snapshots of it on the hosts. `config/` can also be its own private git repository.

## Find or change a setting

| File | Holds |
|---|---|
| `config/inventory.yml` | The hosts: a nickname each, and how to SSH in (`ansible_host`, `ansible_user`, `ansible_ssh_private_key_file`) |
| `config/group_vars/all/vars.yml` | Your values for every host |
| `config/host_vars/<host>/vars.yml` | One host's values: `stacks`, `drives`, the switches |
| `config/group_vars/all/vault.yml` | Secrets every host shares |
| `config/host_vars/<host>/vault.yml` | One host's secrets |
| `config/stacks/<name>/` | Your own stacks, and a `compose.override.yml` that changes a shipped one ([extending.md](./extending.md)) |

The nickname in the inventory is not a DNS name; it names the host's `host_vars/<nickname>/` folder and is what `--limit` and the `just <command> <host>` recipes take.

```bash
just settings              # every setting: its comment, its default and where you override it
just settings gitea        # only the settings with "gitea" in their name
just edit vars --all       # open config/group_vars/all/vars.yml in your editor
just edit vars --host pinas   # open config/host_vars/pinas/vars.yml
```

A `CAUTION:` in a setting's comment says what changing the value later does. To apply a change, [deploy](./deploy.md).

`just edit` asks for an argument you leave out. It opens `$VISUAL` or `$EDITOR` (`-c` asks which editor, `--editor <command>` names one). It does not create a missing file: `just setup <host>` does.

## Edit a secret

```bash
just edit vault --all          # the shared vault
just edit vault --host pinas   # one host's vault
```

The vault is encrypted again when the editor closes the file. The comments in `config.example/`'s two `vault.yml` files say what each secret is for.

- A login is two names, `vault_<service>_user` and `vault_<service>_password`, in the same vault.
- Names are flat (`vault_gitea_oidc_secret`, not a nested `vault_gitea`): Ansible replaces a dictionary whole and never merges two.
- A name in both vaults takes the host's value. Move a secret between vaults; do not copy it.
- `just setup <host>` adds the random secrets that are missing and never changes one that exists.

Without `just edit`, from the repo root:

```bash
ansible-vault edit --vault-password-file config/.vault-pass config/group_vars/all/vault.yml   # --vault-password-file: where the vault password is
head -1 config/group_vars/all/vault.yml   # must print a line starting with $ANSIBLE_VAULT
```

The second command checks the file is encrypted: an unencrypted vault still deploys, with its secrets in plain text on the laptop.

## Sync `config/` between laptops

```bash
just sync push         # upload config/ to every host as a new snapshot
just sync pull         # take what changed on the hosts since your last push or pull
just sync diff         # list the files that differ from each host's newest snapshot
just sync list         # list each host's snapshots
just sync wipe pinas   # delete every copy of config/ kept on one host
```

`just deploy` and `just edit` pull before and push after; `just preview` only pulls. `--limit` does not narrow the sync: it covers every host in the inventory, and skips one it cannot reach.

- **What a host keeps.** Its 20 newest snapshots, in `~/.simple-nas/config/`, readable only by the deploy user. It gets the shared files and its own vault, never another host's vault and never `.vault-pass`.
- **Conflicts.** Nothing is merged. A file changed both on this laptop and on a host since the last sync stops the command. `just sync pull --force` takes the host's copy and keeps yours in `config/.sync-backup/`. `just sync push --force` uploads yours; the host's copy stays in its older snapshot.
- **Deletes.** A file deleted on one laptop is deleted on the others at their next pull, unless they changed it. The deleted copy goes to `config/.sync-backup/`.
- **Not synced.** `.vault-pass`, the sync's own `.sync.json` and `.sync-backup/`, and any `.git/` folder.

## Keep `config/` in git

A private git repository of its own gives `config/` a history and a copy off your laptops. The sync works the same beside it, and vault files stay encrypted in git.

```bash
cd config && git init -b main                                        # from the repo root; -b main: name the first branch
cp ../config.example/.gitignore ../config.example/.gitattributes .   # leave out .vault-pass and the sync's state; mark vault.yml for the diff below
git add -A && git commit -m config                                   # -A: every file not ignored
git remote add origin <private repo URL> && git push -u origin main  # -u: later pushes need no arguments
```

Once per laptop, make `git diff` and `git log -p` show vault changes decrypted. The setting is global because git never runs a command that a repository names itself.

```bash
git config --global diff.ansible-vault.textconv "sh -c 'ansible-vault view --vault-password-file .vault-pass \"\$0\" 2>/dev/null || cat \"\$0\"'"
# textconv: the command git runs on each vault.yml before comparing; it shows a file it cannot decrypt as it is
```

## Set up a second laptop

1. Clone the repo, install the tools ([setup.md](./setup.md#1-install-the-tools-on-the-laptop)) and run `just deps`.
2. Get `config/`, one of two ways:

   ```bash
   git clone <config repo URL> config   # config/ is in git: run this in the repo root
   ```

   Otherwise copy `config/inventory.yml` from the first laptop; step 4 fetches the rest.
3. Put the vault password from your password manager in `config/.vault-pass`:

   ```bash
   chmod 600 config/.vault-pass   # 600: only you can read it
   ```

4. Fetch what the hosts have:

   ```bash
   just sync pull
   ```

## If it breaks

### `sync: ... changed both here and on <host>`

A file changed on this laptop and on another since the last sync. `just sync diff` lists the files; then choose a side as in [Conflicts](#sync-config-between-laptops).

### `sync: <host> has changes you do not`

A push found a conflict. Run `just sync pull` first, or `just sync push --force` to keep yours.

### `<host>: skipped, not reachable`

The sync could not SSH to that host and went on without it. The host gets the snapshot at the next sync that reaches it.

### `sync: config/ needs inventory.yml and .vault-pass`

The sync finds the hosts through those two files. See [Set up a second laptop](#set-up-a-second-laptop).

### The vault password is lost

See [recover.md](./recover.md).
