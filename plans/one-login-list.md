# One login list: deploy the consistency-audit branch

> **Status: active plan. Delete this file when both hosts are deployed; git history keeps it.** It records one owner's steps, not conventions: the rules are in AGENTS.md and the code.

Waiting on the owner. The branch `consistency-audit` renames settings and vault keys, and `config/` is already migrated to it (its commits, unpushed, say what changed): one `vault_users` list in the shared vault with `app_passwords`, `app_users` with a `"*"` entry, a `"*"` entry in `copyparty_folders` in place of `copyparty_admins`, `ntfy_access` in place of `ntfy_logins`, the `vault_cloudflare_*` names, a required `fstype` on every drive. `main` does not match `config/`, so merge before any deploy.

1. Merge the branch into `main`, then push the `config/` repo.
2. On each host, preview. A preview does not show a stack's `.env` or `copyparty.conf`, since they hold secrets ([deploy.md](../docs/deploy.md#preview-a-deploy)), so run the two host commands before and after the deploy of step 3 and compare: each Tinyauth rule should allow the same people, and Copyparty should gain no password login (a person gets one only from `app_passwords.copyparty`).

   ```bash
   just preview stacks --limit pinas   # stacks: every stack's files; --limit: one host, then repeat for pi4
   ```

   ```bash
   # on the host
   sudo grep -E '_CONFIG_DOMAIN|_USERS_ALLOW' /opt/stacks/tinyauth/.env   # each app's name and the people it opens to
   sudo sed -n '/^\[accounts\]/,/^$/p' <copyparty_config_dir>/copyparty.conf | cut -d: -f1   # the login names, no passwords
   ```

3. Deploy each host, then sign in: the login page with your password, Copyparty through it (or on its host port with `app_passwords.copyparty`, if you gave yourself one), and the ntfy app with `app_passwords.ntfy`.
4. Delete `scratch/vault-backup/` once the logins work, then this file.
