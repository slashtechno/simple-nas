# Gitea

Git hosting with its own accounts, and an optional Actions runner.

## Turn it on

1. Add `gitea` to the host's `stacks`. With Tinyauth sign-in, list it after `tinyauth`.
2. Settings (`just settings gitea`):
   - `gitea_root_url` is the one address Gitea puts in links, clone URLs and its Tinyauth sign-in. It defaults to `https://git.<first private domain>/`. A host with no `caddy_private_domains` must set it. Set it as well for a public name through a tunnel.
   - `gitea_ssh_domain`: set it when SSH clones need another name. A Cloudflare tunnel carries only HTTP.
   - The web UI is on `gitea_port` (3000) and SSH clones on `gitea_ssh_port` (2222).
3. Optional vault entries: `vault_gitea_runner_token` starts the Actions runner (empty: no runner). `vault_gitea_oidc_secret` is for the Tinyauth sign-in.
4. Deploy. Registration is off, so the accounts are the ones an admin makes.

```bash
just deploy gitea --limit pinas   # deploy this one stack to the host pinas
```

- **Public access:** a `cloudflared_ingress` entry with service `http://gitea:3000`.
- **Sign in with Tinyauth:** `gitea_sso_enabled: true` ([Sign in with Tinyauth](../../../docs/web-and-login.md#sign-in-with-tinyauth-oidc)). A first Tinyauth sign-in opens Gitea's link page, where you attach it to your existing account.
- **Backups:** `dump.sh` runs `gitea dump` before each backup. Restore: [backups.md](../../../docs/backups.md#restore-gitea).

<details>
<summary>Gotchas</summary>

- Gitea runs as uid and gid 1000, so the Ansible user must have both. The deploy stops otherwise.
- The Tinyauth client id is `gitea`. Changing it orphans every linked account.
- The SSH host keys are left out of the backup: Gitea makes new ones, and SSH clients then warn once.

</details>
