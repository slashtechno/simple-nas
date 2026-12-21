# One login list: deploy the consistency-audit branch

> **Status: active plan. Delete this file when both hosts are deployed; git history keeps it.** It records one owner's steps, not conventions: the rules are in AGENTS.md and the code.

Waiting on the owner. The branch `consistency-audit` renames settings and vault keys, and `config/` is already migrated to it (its commits, unpushed, say what changed): one `vault_users` list in the shared vault, `ntfy_access` in place of `ntfy_logins`, the `vault_cloudflare_*` names, a required `fstype` on every drive. `main` does not match `config/`, so merge before any deploy.

1. Merge the branch into `main`, then push the `config/` repo.
2. On each host, preview and read the diff: the `.env` files of Tinyauth, Copyparty and ntfy should change only in order and hashes, and `copyparty.conf` gains your own password login, since you are named in its folders: it opens Copyparty's host port and tunnel too. To keep it to the login page, add a `totp` code to your entry first ([login.md](../docs/login.md#add-two-factor-codes)).

   ```bash
   just preview stacks --limit pinas   # stacks: every stack's files; --limit: one host, then repeat for pi4
   ```

3. Deploy each host, then sign in: the login page, Copyparty on its host port with your password, and the ntfy app.
4. Delete `scratch/vault-backup/` once the logins work, then this file.
