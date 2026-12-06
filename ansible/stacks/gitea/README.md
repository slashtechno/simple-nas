# Gitea

Git hosting with its own accounts and an optional Actions runner ([Gitea](https://about.gitea.com)), at `https://git.<each private domain>` and on a host port.

## Turn it on

1. Add `gitea` to the host's `stacks`. It runs without Caddy too: then set `gitea_root_url`.
2. Deploy:

   ```bash
   just deploy gitea --limit pinas   # this one stack, on the host pinas
   ```

3. Open Gitea. Registration is off, so the accounts are the ones an admin makes.

Optional:

- **Actions runner:** put a runner registration token from Gitea in `vault_gitea_runner_token` and deploy. Empty runs no runner.
- **Sign in with Tinyauth:** list `gitea` after `tinyauth`, set `gitea_sso_enabled: true` and put `vault_gitea_oidc_secret` in the vault ([login.md](../../../docs/login.md)). A first Tinyauth sign-in opens Gitea's link page, where you attach it to your existing account.
- **A public name:** a `cloudflared_ingress` entry with `service: http://gitea:3000`, and `gitea_root_url` set to that name ([web-access.md](../../../docs/web-access.md)).

## Data

- `gitea_data_dir` (fast drive): repositories, settings and the SQLite database. The backup covers it, and `dump.sh` runs `gitea dump` before each backup for a consistent copy (`gitea-dump-*.zip`).
- `gitea_runner_data_dir` (fast drive): the runner's registration. The backup covers it.
- The SSH host keys are left out. Gitea makes new ones after a restore, and SSH clients warn once.

Restore: [recover.md](../../../docs/recover.md).

## Settings worth knowing

- `gitea_root_url`: the one address Gitea puts in links, clone URLs and its Tinyauth sign-in. Default: `https://git.<first private domain>/`. The Tinyauth sign-in works on this name only; the password login works on every name.
- `gitea_ssh_domain`: the host name in SSH clone URLs. Set it when the web name does not point at the host itself: a Cloudflare tunnel carries only HTTP.
- `gitea_port`, `gitea_ssh_port`: the web page and SSH clones on the host.
- `gitea_subdomain`: the `git` in its Caddy names.

The rest: `just settings gitea`.

## If it breaks

### The deploy stops: Gitea runs as uid and gid 1000

The Ansible user on the host must have uid and gid 1000, because Gitea writes its data as that user.

### Linked accounts are gone after a change

The Tinyauth client id is the stack's name, `gitea`. Changing it orphans every linked account.
