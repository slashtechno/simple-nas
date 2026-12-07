# Config

`config/` is the folder on the laptop that holds everything about your hosts: the inventory, your settings, the secrets and your own stacks. Needs: `uv` for `just edit`.

## How it works

The repo holds the code and every default; `config/` holds only your values, and the repo's git ignores it. `just setup <host>` creates it from `config.example/`.

A setting's default and comment are in `ansible/roles/<role>/defaults/main.yml`; a shipped stack's are in its own file, `ansible/roles/stacks/defaults/main/<stack>.yml`. You never edit those files. A value in a host's `vars.yml` beats the shared `vars.yml`, which beats the default.

Secrets are in vault files: one shared, one per host, all encrypted with the password in `config/.vault-pass`. That file stays on your laptops and in your password manager: neither the sync nor git carries it.

`just sync` keeps `config/` the same on every laptop by storing snapshots of it on the hosts.

## Find or change a setting

| File | Holds |
|---|---|
| `config/inventory.yml` | The hosts: a nickname each, and how to SSH in |
| `config/group_vars/all/vars.yml` | Your values for every host |
| `config/host_vars/<host>/vars.yml` | One host's values: `stacks`, `drives`, the switches |
| `config/group_vars/all/vault.yml` | Secrets every host shares |
| `config/host_vars/<host>/vault.yml` | One host's secrets |
| `config/stacks/<name>/` | Your own stacks, and overrides of shipped ones ([extending.md](./extending.md)) |

A host's nickname in the inventory is not a DNS name; it names its `host_vars/<nickname>/` folder and is what `--limit` and `just <command> <host>` take.

```bash
just settings                 # every setting: its comment, its default and where you override it
just settings gitea           # only the settings with "gitea" in their name
just edit vars --all          # open the shared vars.yml in your editor
just edit vars --host pinas   # open one host's vars.yml
```

`just edit` asks for what you leave out and opens `$VISUAL` or `$EDITOR` (`--editor <command>` names another); `just setup <host>` creates a missing file. A `CAUTION:` in a setting's comment says what changing the value later does. To apply a change, [deploy](./deploy.md).

## Edit a secret

```bash
just edit vault --all          # the shared vault
just edit vault --host pinas   # one host's vault
```

The vault is encrypted again when the editor closes. The comments in `config.example/`'s vaults say what each secret is for.

- A login is two names in the same vault: `vault_<service>_user` and `vault_<service>_password`.
- Names are flat (`vault_gitea_oidc_secret`, not a nested `vault_gitea`): Ansible replaces a dictionary whole and never merges two.
- A name in both vaults takes the host's value, so move a secret between vaults; do not copy it.
- `just setup <host>` adds missing random secrets and never changes an existing one.

Without `just edit`, from the repo root:

```bash
ansible-vault edit --vault-password-file config/.vault-pass config/group_vars/all/vault.yml   # --vault-password-file: where the vault password is
head -1 config/group_vars/all/vault.yml   # must print $ANSIBLE_VAULT...: an unencrypted vault still deploys, its secrets in plain text on the laptop
```

## Sync `config/` between laptops

```bash
just sync push         # upload config/ to every host as a new snapshot
just sync pull         # take what changed on the hosts since your last push or pull
just sync diff         # list the files that differ from each host's newest snapshot
just sync list         # list each host's snapshots
just sync wipe pinas   # delete every copy of config/ kept on one host
```

`just deploy` pulls and pushes before the playbook runs, `just edit` pulls before and pushes after, and `just preview` only pulls. `--limit` does not narrow the sync: it covers every host in the inventory and skips one it cannot reach, which gets the snapshot at the next sync that reaches it.

- **What a host keeps.** Its 20 newest snapshots, in `~/.simple-nas/config/`, readable only by the deploy user: the shared files and its own vault, never another host's vault or `.vault-pass`.
- **Conflicts.** Nothing is merged. A file changed both on this laptop and on a host since the last sync stops the command. `just sync pull --force` takes the host's copy and keeps yours in `config/.sync-backup/`; `just sync push --force` uploads yours, and the host's copy stays in its older snapshot.
- **Deletes.** A file deleted on one laptop is deleted on the others at their next pull, unless they changed it; the deleted copy goes to `config/.sync-backup/`.
- **Not synced.** `.vault-pass`, `.sync.json`, `.sync-backup/` and any `.git/` folder.

## Keep `config/` in git

A private git repository of its own gives `config/` a history and a copy off your laptops. The sync works the same beside it, and vault files stay encrypted in git.

```bash
cd config && git init -b main                                        # from the repo root; -b main: name the first branch
cp ../config.example/.gitignore ../config.example/.gitattributes .   # leave out .vault-pass and the sync's state
git add -A && git commit -m config                                   # -A: every file not ignored
git remote add origin <private repo URL> && git push -u origin main  # -u: later pushes need no arguments
```

To see vault changes decrypted in `git diff` and `git log -p`, run once per laptop the command in the comment at the top of `config/.gitattributes`.

## Set up a second laptop

1. Clone the repo, install the tools ([setup.md](./setup.md#1-install-the-tools-on-the-laptop)) and run `just deps`.
2. Get `config/`: clone its git repository, or copy only `config/inventory.yml` from the first laptop.
3. Put the vault password from your password manager in `config/.vault-pass`.
4. Fetch the rest from the hosts:

   ```bash
   git clone <config repo URL> config   # step 2, when config/ is in git; run it in the repo root
   chmod 600 config/.vault-pass         # step 3; 600: only you can read it
   just sync pull                       # step 4
   ```

## If it breaks

### `sync: ... changed both here and on <host>`

A file changed on this laptop and on another since the last sync. `just sync diff` lists the files; then choose a side as in [Conflicts](#sync-config-between-laptops). The other `sync:` messages state their fix.
