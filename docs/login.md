# Login

[Tinyauth](https://tinyauth.app/docs/about/): one login page in front of the apps that have none, and a sign-in provider for the apps that have their own. Switch: `tinyauth` in the host's `stacks`, before any app that signs in through it. Settings: `just settings tinyauth`. Needs: the `caddy` stack with a private domain ([web-access.md](./web-access.md#give-the-host-a-private-domain)).

## How it works

```mermaid
sequenceDiagram
  participant B as Browser
  participant C as Caddy
  participant T as Tinyauth
  participant A as App
  B->>C: https://dozzle.pinas.example.com
  C->>T: may this request pass?
  T-->>C: no session
  C-->>B: go to https://auth.pinas.example.com
  B->>T: name, password, code
  T-->>B: session cookie for pinas.example.com
  B->>C: the same request, with the cookie
  C->>T: may this request pass?
  T-->>C: yes, and who it is
  C->>A: request + Remote-User, Remote-Name, Remote-Email, Remote-Groups
```

Caddy asks Tinyauth about every request to a name that imports `tinyauth_forwarder` (forward auth). The app gets the signed-in user in four headers and trusts them, which is safe because only Caddy shares its network.

Tinyauth knows users, not apps: every user passes every protected name, and any limit comes from the app.

Gitea and Immich work the other way round: they keep their own accounts and add a "Sign in with Tinyauth" button (OpenID Connect, OIDC).

Each host runs its own Tinyauth with its own sessions.

## Add a user or change a password

1. Open the vault that holds the users:

   ```bash
   just edit vault --all          # the users every host shares
   just edit vault --host pinas   # or this host's own list, which replaces the shared one
   ```

2. Add or change an entry of `vault_tinyauth_users`:

   ```yaml
   vault_tinyauth_users:
     - name: alice
       password: "a long random password"
       email: alice@example.com   # optional: the address apps see, and what a provider login is matched by
   ```

3. Deploy:

   ```bash
   just deploy tinyauth --limit pinas   # --limit: this host only
   ```

A user with an `email` has a name of lower-case letters, digits and `-` only. Other [Tinyauth settings](https://tinyauth.app/docs/reference/configuration/) go in `tinyauth_environment`; a secret among them goes in the vault and is written as `"{{ vault_my_secret }}"`.

## Add two-factor codes

Tinyauth asks a user who has a `totp` secret for a six-digit code after the password.

1. Make a secret:

   ```bash
   python3 -c "import base64, os; print(base64.b32encode(os.urandom(20)).decode())"   # 32 random base32 letters
   ```

2. Add `totp: "THE32LETTERSECRET"` to the user in `vault_tinyauth_users` and deploy `tinyauth`.
3. In an authenticator app, choose "enter a setup key" and paste the secret. The app's defaults (time-based, 6 digits, 30 seconds) are right.

A provider login skips the code: the second factor belongs to the password.

## Add a provider login

Sign in to Tinyauth with GitHub, Google or another OpenID Connect provider.

1. Make an OAuth app at the provider. Its callback URL is `https://auth.pinas.example.com/api/oauth/callback/github` (or `google`).
2. Put the client secret in the vault, and the client in the host's `vars.yml`:

   ```yaml
   tinyauth_environment:
     TINYAUTH_OAUTH_PROVIDERS_GITHUB_CLIENTID: "the client id"
     TINYAUTH_OAUTH_PROVIDERS_GITHUB_CLIENTSECRET: "{{ vault_tinyauth_github_secret }}"
     TINYAUTH_OAUTH_AUTOREDIRECT: github   # optional: skip the login page and go straight to GitHub
   ```

3. Give each person who may sign in this way an `email` in `vault_tinyauth_users`, and deploy `tinyauth`.

A provider accepts any of its accounts, so the deploy lets in only the emails of the users in `vault_tinyauth_users`. It stops if no user has one, or if `tinyauth_environment` sets a whitelist itself. Name each user after their provider login, so both ways of signing in give apps the same name ([Limits](#limits)). Another provider (Pocket ID, Authentik, Keycloak) takes its own id in place of `GITHUB`, plus its URLs ([Tinyauth's guide](https://tinyauth.app/docs/guides/other-oauth/)).

## Let an app sign in through Tinyauth

For Gitea and Immich. The app's password login stays, so a Tinyauth problem does not lock you out.

1. Set `gitea_sso_enabled: true` or `immich_sso_enabled: true` in the host's `vars.yml`.
2. Check the vault has `vault_gitea_oidc_secret` or `vault_immich_oidc_secret` (`just setup pinas` fills in missing random secrets). Immich also needs `vault_immich_api_key`: [its README](../ansible/stacks/immich/README.md).
3. Deploy Tinyauth and the app together:

   ```bash
   just deploy tinyauth,gitea,immich --limit pinas   # Tinyauth learns the client, the app learns Tinyauth
   ```

4. Create each person's account in the app: neither app creates accounts on its own.
   - Immich finds the account by email: the user's `email`, otherwise `<name>@<first private domain>`.
   - Gitea asks, at the first Tinyauth sign-in, for an existing Gitea name and password, and links the two.

To change a secret, put the new value in the vault and run the same deploy. The deploy writes it into the app, so do not edit it there.

An app of your own becomes a client, or sits behind the login, as [extending.md](./extending.md) describes.

## Limit who may use an app

| App | Who gets in |
|---|---|
| Behind the login, no login of its own (Dozzle, Scrutiny, Homepage, Dockge, Garage's web UI, the unlock page) | Every Tinyauth user |
| The backup viewer | The users in `backup_viewer_users` |
| Gitea and Immich | Whoever has an account there |
| Copyparty with `copyparty_sso_enabled` | Every Tinyauth user opens the page; folder access is [Copyparty's](../ansible/stacks/copyparty/README.md) |
| A stack of your own that reads `service_users` | The users listed for it |

`service_users` names, per stack, the Tinyauth users the app lets in:

```yaml
service_users:     # config/group_vars/all/vars.yml, or a host's vars.yml
  myapp: [alice, bob]
```

The list does nothing by itself: the stack's `.env.j2` must pass `service_users.myapp` to the app, as an OIDC allow list or a list the app checks `Remote-User` against. No shipped stack reads it. The `tinyauth` deploy stops for a name not in `vault_tinyauth_users`, a key that is no stack, an empty list (it would leave the app open), or a stack on this host whose `.env.j2` does not read its entry (the list would protect nothing).

## Change how long a session lasts

`tinyauth_session_expiry` is the number of seconds you can stay away before signing in again; each visit pushes it out. Set it and deploy `tinyauth`. `TINYAUTH_AUTH_SESSIONEXPIRY` in `tinyauth_environment` wins over it.

## Log everyone out

Sessions are a database in `tinyauth_data_dir`, which a deploy keeps. On the host:

```bash
docker stop tinyauth    # nothing writes the database while you delete it
# delete the database file in tinyauth_data_dir (`just settings tinyauth_data_dir` prints the path); keep the oidc folder
docker start tinyauth
```

The `oidc` folder holds the keys Gitea and Immich check Tinyauth's sign-ins with.

## Limits

- **Clients that cannot show a web page** (phone apps, git, WebDAV, webhooks) get a 401 from a name behind the login. Such an app keeps its own login on the `services` network, as Gitea and Immich do.
- **No recovery codes.** For a lost phone, delete the user's `totp` line, deploy, and enrol with a new secret. Keep the vault password somewhere other than the phone.
- **One person, several names.** A password login and a provider login give the session different names unless the user is named after the provider login; Tinyauth cannot link them. To the apps, a name not in `vault_tinyauth_users` is another person: `service_users` takes only vault names, and Immich and Gitea see a new login that you link to the account by hand. Renaming a user also needs that link again.
- **A provider login can become another user.** Do not give an `email` to someone whose provider login name equals another user's name: they would be that user in every app.
- **Provider emails are not checked.** A provider where anyone may register any address lets anyone in.
- **Where the sign-in button works.** Immich: on every private domain and each `immich_extra_origins` entry. Gitea: on `gitea_root_url`'s name only. Turning `immich_sso_enabled` off leaves the sign-in block in Immich: clear it under Administration, Settings, Authentication.

## If it breaks

### The names behind the login do not open

Tinyauth is down, and Caddy lets nothing past without its answer. Find out why, then deploy it again:

```bash
docker ps -a --filter name=tinyauth    # on the host: running, restarting or stopped?
docker logs tinyauth                   # why
just deploy tinyauth --limit pinas     # on the laptop
```

Meanwhile, an app with a host port opens at `http://pinas:<port>` with its own login ([which apps](./web-access.md#choose-how-to-expose-an-app)), and `just unlock pinas` stands in for the unlock page.

<details>
<summary>Why the vault holds plain passwords</summary>

Tinyauth wants bcrypt hashes. The deploy hashes each password into Tinyauth's `.env` (mode 0600) with a fixed salt, so an unchanged password gives an unchanged file.

</details>

<details>
<summary>How a stack becomes an OIDC client</summary>

A stack in `stacks` with an `oidc-client.yml.j2` (`name`, `secret`, `redirect_uris`) is a client; its client id is the stack's name. `ansible/stacks/gitea/oidc-client.yml.j2` is the example. The redirect URIs must match the app's exactly. The issuer is `https://auth.<first private domain>`; a container on the `services` network reaches that name through Caddy, which answers it there.

</details>
