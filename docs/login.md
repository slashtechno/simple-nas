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

Caddy asks Tinyauth about every request to a name that imports `tinyauth_forwarder` (forward auth). The app gets the signed-in user in four headers and trusts them. That is safe because only Caddy can reach it: each app whose only login is Tinyauth has a network of its own, `login-<stack>`, shared with Caddy alone, and publishes no port. Caddy also removes Tinyauth's cookies from every request but Tinyauth's own, so no app gets your session.

Tinyauth also decides which apps each user may open. Each deploy of `tinyauth` writes it one rule for every stack and `caddy_sites` address of the host ([Decide who may open an app](#decide-who-may-open-an-app)). On a host that runs Dockge, a stack made in Dockge takes its rule from its labels ([Dockge](../ansible/stacks/dockge/README.md#settings-worth-knowing)). A name with no rule is closed to everyone.

Gitea and Immich work the other way round: they keep their own accounts and add a "Sign in with Tinyauth" button (OpenID Connect, OIDC).

Each host runs its own Tinyauth with its own sessions, at one address: private by default, or public to [cover public names too](#put-the-login-in-front-of-a-public-name).

## Add a user or change a password

`vault_users`, in the shared vault, is every login on every host: people and programs, each a `user` and a `password` (or, for ntfy, a `token`). Each app takes only the entries it names:

| App | Takes the entries | Which sign in with |
|---|---|---|
| The login page (Tinyauth) | with `login: true` | their password, and their `totp` code if they have one |
| Copyparty | named in `copyparty_admins`, a folder's `access` or `copyparty_drives_access` ([its README](../ansible/stacks/copyparty/README.md#folders-and-logins)) | their password; a person with a `totp` code has none and comes through the login page |
| ntfy | named in `ntfy_access` ([alerts.md](./alerts.md#run-your-own-ntfy-server)) | their password or `token` |

So one person has one password everywhere. A program (an app writing to its Copyparty folder, the hosts' alerts) is an entry without `login`: the login page refuses it, and it opens only what names it. `just setup` starts the list with you and `hosts`.

1. Open the shared vault:

   ```bash
   just edit vault --all
   ```

2. Add or change an entry of `vault_users`:

   ```yaml
   vault_users:
     - user: alice
       password: "a long random password"
       login: true                # signs in on the login page; leave it out for a program
       email: alice@example.com   # optional: the address apps see, and what a provider login is matched by
     - user: myapp                # a program: opens only what names it, such as a Copyparty folder
       password: "another long random password"
   ```

3. Deploy each app that takes the entry, on each host that runs it:

   ```bash
   just deploy tinyauth,copyparty,ntfy --limit pinas   # --limit: this host only; leave out an app the host does not run
   ```

A user with an `email` needs a `user` of lower-case letters, digits and `-` only; the deploy stops otherwise. Two entries with one `user` stop it too. Other [Tinyauth settings](https://tinyauth.app/docs/reference/configuration/) go in `tinyauth_environment`; a secret among them goes in the vault and is written as `"{{ vault_my_secret }}"`.

## Add two-factor codes

1. Make a secret:

   ```bash
   python3 -c "import base64, os; print(base64.b32encode(os.urandom(20)).decode())"   # 32 random base32 letters
   ```

2. Add `totp: "THE32LETTERSECRET"` to the user in `vault_users` and deploy `tinyauth`, and `copyparty` if its settings name the user. A user with a code has no Copyparty password, since it would skip the code: they reach Copyparty only through the login page, so on a host whose Copyparty names them set `copyparty_sso_enabled: true` first, or the deploy stops. ntfy still takes their password: it opens topics, not files, and its phone app cannot ask for a code.
3. In an authenticator app, choose "enter a setup key" and paste the secret. The app's defaults (time-based, 6 digits, 30 seconds) are right.

A provider login skips the code.

## Add a provider login

1. Make an OAuth app at the provider. Its callback URL is `tinyauth_url` plus `/api/oauth/callback/github` (or `google`): `https://auth.pinas.example.com/api/oauth/callback/github` by default.
2. Put the client secret in the vault, and the client in the host's `vars.yml`:

   ```yaml
   tinyauth_environment:
     TINYAUTH_OAUTH_PROVIDERS_GITHUB_CLIENTID: "the client id"
     TINYAUTH_OAUTH_PROVIDERS_GITHUB_CLIENTSECRET: "{{ vault_tinyauth_github_secret }}"
     TINYAUTH_OAUTH_AUTOREDIRECT: github   # optional: skip the login page and go straight to GitHub
   ```

3. Give each person who may sign in this way an `email` in `vault_users`, the address of their account at the provider, and deploy `tinyauth`. Apps see another user name for such a login ([Limits](#limits)). The user keeps a password too, which the login page still accepts.

A provider accepts any of its accounts, so the deploy lets in only the emails of the people in `vault_users`. It stops if no user has one, or if `tinyauth_environment` sets a whitelist itself. Another provider (Pocket ID, Authentik, Keycloak) takes its own id in place of `GITHUB`, plus its URLs ([Tinyauth's guide](https://tinyauth.app/docs/guides/other-oauth/)).

## Let an app sign in through Tinyauth

For Gitea and Immich. The app's password login stays, so a Tinyauth problem does not lock you out. An app of your own becomes a client as [extending.md](./extending.md#choose-how-people-sign-in) describes.

1. Set `gitea_sso_enabled: true` or `immich_sso_enabled: true` in the host's `vars.yml`.
2. Check the vault has `vault_gitea_oidc_secret` or `vault_immich_oidc_secret` (`just setup pinas` fills in missing random secrets). Immich also needs `vault_immich_api_key`: [its README](../ansible/stacks/immich/README.md).
3. Deploy Tinyauth and the app together:

   ```bash
   just deploy tinyauth,gitea,immich --limit pinas   # Tinyauth learns the client, the app learns Tinyauth
   ```

4. Create each person's account in the app: neither app creates accounts on its own.
   - Immich finds the account by email: the user's `email`, otherwise `<user>@<the parent of tinyauth_url>` (`alice@pinas.example.com` by default).
   - Gitea asks, at the first Tinyauth sign-in, for an existing Gitea name and password, and links the two.

To change a secret, put the new value in the vault and run the same deploy. The deploy writes it into the app, so do not edit it there.

## Decide who may open an app

Two lists decide it, and a user gets into an app only when both allow it:

- **The app's list,** `app_users` in `vars.yml`: an app listed there is open only to the users it names. An app not listed is open to every user, Dockge (root on the host) and the backup viewer (every backed-up file) included: list those before you add a user who should not have them.
- **The user's list,** `apps` on the user in `vault_users`: a user with one may open only those apps. A user without one may open every app.

An app is a stack's name, or a `caddy_sites` address that imports `tinyauth_forwarder`, written as it is there. An address that is a stack's own name (`http://dockge.<first private domain>`) is that stack, so `dockge` in `app_users` covers both.

```yaml
# config/group_vars/all/vars.yml, or a host's vars.yml
app_users:
  backups: [alice]        # the backup viewer can download any backed-up file
  myapp: [alice, bob]
```

```yaml
# just edit vault --all
vault_users:
  - {user: alice, password: "...", login: true, email: alice@example.com}
  - {user: carol, password: "...", login: true, apps: [dozzle, myapp]}   # carol opens these two and nothing else
```

Then deploy Tinyauth, and any app that reads its list:

```bash
just deploy tinyauth,backups --limit pinas   # tinyauth: the rules; backups: the viewer checks its list a second time
```

**Where the rule is applied:**

- **Apps behind the login** (Dozzle, Scrutiny, the backup viewer, the unlock page, Copyparty's private name with `copyparty_sso_enabled`, your own with `tinyauth_forwarder`): Tinyauth refuses anyone the lists leave out, before the app sees the request. A GitHub or Google login counts as the user with that email.
- **Apps that sign in through Tinyauth's OIDC** (your own stack, say): Tinyauth signs in any user, so the app must apply the list itself. Its `.env.j2` passes `app_access.<stack>`, the worked-out list of users who may open it, to the app. The deploy stops if such an app is limited but its `.env.j2` does not read it.
- **Apps with their own accounts** (Gitea, Immich, Copyparty without single sign-on): whoever has an account there gets in. Neither list can limit them, so for a person who should open only such an app, make them an account in it and no `vault_users` entry with `login: true`: an entry there opens the other apps too.

The deploy stops for an app here whose files neither import `tinyauth_forwarder` nor read `app_access.<stack>`. It also stops for a name that is no user, no stack and no `caddy_sites` address; for an empty list; and for a named app that no user may open. Its message starts `Who may open what`.

The rules are part of Tinyauth's settings: with a new stack or site behind the login, deploy everything or [deploy caddy and tinyauth with it](../ansible/stacks/README.md#turn-a-stack-on). A stack made in Dockge says who may open it in its own labels ([Dockge](../ansible/stacks/dockge/README.md#give-a-stack-made-in-dockge-a-name-or-a-tile)).

## Put the login in front of a public name

Where a name opens is decided by DNS: a private name on the tailnet, a public one through the [tunnel](./web-access.md#publish-a-public-hostname). Who may open it is decided by [the two lists](#decide-who-may-open-an-app), whichever way it is reached. The login only has to be able to see the name: its cookie goes to the names under the parent of `tinyauth_url`, the login page's one address. The default, `auth.<first private domain>`, covers the private names only. On a free Cloudflare plan a public name is one level under a zone (its certificate covers `*.example.com`, not `*.pinas.example.com`), so move the login page there too, named after the host. Its cookie then covers the whole zone, and one sign-in opens private and public names alike:

```yaml
tinyauth_url: https://auth-pi.example.com            # its parent, example.com, holds every name behind the login
cloudflared_ingress:                                    # the tunnel hands both names to Caddy; Tinyauth serves its own
  - {hostname: auth-pi.example.com, service: "http://caddy:80"}
  - {hostname: myapp.example.com, service: "http://caddy:80"}
caddy_sites:                                            # an http:// site, because Cloudflare ends the TLS
  http://myapp.example.com: {import: tinyauth_forwarder, reverse_proxy: "myapp:8080"}
app_users:                                              # optional: a caddy_sites address is an app of its own
  http://myapp.example.com: [alice]
```

```bash
just deploy caddy,tinyauth,cloudflared --limit pinas   # Caddy gets the site, Tinyauth the new address, Cloudflare the two hostnames
```

Deploy too each app that [signs in through Tinyauth](#let-an-app-sign-in-through-tinyauth), and change the callback URL of any [provider login](#add-a-provider-login): both follow `tinyauth_url`. Every device, on the tailnet too, then signs in on the public page.

A public page can be tried from anywhere. Tinyauth locks a user name for 5 minutes after 3 wrong passwords, about 860 guesses a day, so every user needs a [code](#add-two-factor-codes) or a password of at least 20 random characters from a password manager; the deploy stops for one with neither. A code also protects a password that leaks; a provider login brings the provider's own two-factor.

Point every public hostname under the cookie's domain at `http://caddy:80` with an `http://` site in `caddy_sites`, as above: a tunnel rule straight to a container skips Caddy, so that app would receive your session.

## Change how long a session lasts

`tinyauth_session_expiry` is the number of seconds you can stay away before signing in again; each visit pushes it out. Set it and deploy `tinyauth`. `TINYAUTH_AUTH_SESSIONEXPIRY` in `tinyauth_environment` wins over it. `TINYAUTH_AUTH_SESSIONMAXLIFETIME` there, a number of seconds no smaller, ends a session at that age whatever the visits.

## Log everyone out

Sessions are a database in `tinyauth_data_dir`, which a deploy keeps. On the host:

```bash
docker stop tinyauth    # nothing writes the database while you delete it
# delete the database file in tinyauth_data_dir (`just settings tinyauth_data_dir` prints the path); keep the oidc folder, whose keys Gitea and Immich check sign-ins with
docker start tinyauth
```

## Limits

- **One cookie domain.** A browser sends Tinyauth's cookie only to names under the parent of `tinyauth_url`, so every name behind the login is there. Caddy removes it from every site's requests, `caddy_sites` included, but a site from labels you write yourself needs `caddy.import: tinyauth_forwarder` or `strip_login_cookie` ([extending.md](./extending.md#choose-how-people-sign-in)). A server under that domain that Caddy does not serve receives it: with the login page one level under a zone, keep that zone for your own. Each host's login page has its own cookie name, so hosts in one zone do not log each other out.
- **A public login page is seen by Cloudflare.** Cloudflare ends the TLS of every public name, so it sees the passwords and codes typed there.
- **A public login page signs in through Cloudflare.** The tunnel carries every sign-in, also for a private name or the unlock page. That adds little: a private name already needs the internet, for its DNS record in Cloudflare and for the tailnet. A device already signed in keeps its session, which Caddy checks with Tinyauth on the host; `just unlock <host>` works over SSH ([encryption.md](./encryption.md#unlock-after-a-boot)).
- **Made-up emails follow the cookie domain.** A user without an `email` gets `<user>@<cookie domain>`; moving the login page changes it, and Immich, which matches accounts by email, then sees a new person.
- **Clients that cannot show a web page** (phone apps, git, WebDAV, webhooks) get a 401 from a name behind the login. Such an app keeps its own login on the `stacks` network, as Gitea and Immich do.
- **Stacks made in Dockge share a network.** They join `tinyauth-apps` ([Dockge](../ansible/stacks/dockge/README.md#give-a-stack-made-in-dockge-a-name-or-a-tile)), so they can reach each other; none of the deploy's stacks is on it. A compose file you run can also claim any name, `tinyauth` included, on a network it shares with Caddy: run only compose files you trust.
- **No recovery codes.** For a lost phone, delete the user's `totp` line, deploy, and enrol with a new secret. Keep the vault password somewhere other than the phone.
- **One person, several names.** A password login gives apps the entry's `user`. A provider login gives them the name at the provider: the GitHub login name, or for Google, which sends none, the email with `_` for `@` (`alice_example.com`). The two match only for a user named after a GitHub login of lower-case letters, digits and `-`. To Immich and Gitea another name, or a renamed user, is another person until you link the account by hand. Never give an `email` to someone whose provider login name equals another entry's `user`: they would be that user in every app.
- **Provider emails are not checked.** A provider where anyone may register any address lets anyone in.

## If it breaks

### The names behind the login do not open

Tinyauth is down, and Caddy lets nothing past without its answer. Find out why, then deploy it again:

```bash
docker ps -a --filter name=tinyauth    # on the host: running, restarting or stopped?
docker logs tinyauth                   # why
just deploy tinyauth --limit pinas     # on the laptop
```

Meanwhile, an app with a host port opens at `http://pinas:<port>` with its own login ([which apps](./web-access.md#choose-how-to-expose-an-app)), and `just unlock pinas` stands in for the unlock page.

### A signed-in user is refused an app

Tinyauth has no rule that lets the user into that name.

- The lists leave the user out ([Decide who may open an app](#decide-who-may-open-an-app)).
- The stack or site is new and `caddy` and `tinyauth` were not deployed since: deploy `caddy,tinyauth`.
- The stack's name is not `<stack>.<first private domain>`, the name its rule is written for.
- A stack made in Dockge has no `tinyauth.apps.<name>.users.allow` label, or `<name>` is not the first part of its private name.
