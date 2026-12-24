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

Tinyauth also decides which apps each user may open. Each deploy of `tinyauth` writes it one rule for every web name behind the login, read from the Compose files and `caddy_sites` ([Decide who may open an app](#decide-who-may-open-an-app)). An app the deploy does not run may bring its rule in its labels ([Dockge](../ansible/stacks/dockge/README.md#settings-worth-knowing)). A name with no rule is closed to everyone.

Gitea and Immich work the other way round: they keep their own accounts and add a "Sign in with Tinyauth" button (OpenID Connect, OIDC).

Each host runs its own Tinyauth with its own sessions, at one address: private by default, or public to [cover public names too](#put-the-login-in-front-of-a-public-name).

## Add a user or change a password

`vault_users`, in the shared vault, holds every name and its secret, for every host, and nothing else. What a name may open is said only by an app's own list in a host's `vars.yml`. In each list the key `"*"` stands for every one of its keys (every app, every folder, every topic), and nobody gets anything they are not named for.

| Entry | Signs in | Named in |
|---|---|---|
| With `tinyauth_login: true` | On the login page, with its `password` and, if it has one, its `totp` code. The page lets it through to each app that names it, Copyparty's browser view included (`copyparty_sso_enabled`) | [`app_users`](#decide-who-may-open-an-app), and `copyparty_folders` for Copyparty |
| Plain: a name and a `password` | In Copyparty itself: a WebDAV client, its host port, a tunnel hostname | `copyparty_folders`, `copyparty_drives_access` ([its README](../ansible/stacks/copyparty/README.md#folders-and-logins)) |
| Plain: a name and a `password` or a `token` | In ntfy itself: the phone app, a host's alerts | `ntfy_access` ([alerts.md](./alerts.md#run-your-own-ntfy-server)) |

Only Tinyauth ever checks a `tinyauth_login` password, so its code always applies. A WebDAV client, Copyparty's host port and the ntfy phone app cannot show that page: they check a name and a password themselves. So a person has one plain entry more for each of them, with a random password saved in that client, like an app password at Google: `you-dav` for Copyparty, `you-phone` for ntfy. The endings are a habit, not a rule. A program (an app writing to its Copyparty folder, the hosts' alerts) is a plain entry too. ntfy refuses a `tinyauth_login` entry, and Copyparty gives it no password. `just setup` starts the vault with `you`, `you-dav`, `you-phone` and `hosts`.

1. Open the shared vault:

   ```bash
   just edit vault --all
   ```

2. Add or change an entry of `vault_users`, a mapping from each name to its secrets:

   ```yaml
   vault_users:
     alice:                       # alice on the login page
       password: "a long random password"
       tinyauth_login: true
       email: alice@example.com   # optional: the address apps see, and what a provider login is matched by
     alice-dav:                   # alice in a WebDAV client or on Copyparty's host port
       password: "a second long random password"
     alice-phone:                 # alice in the ntfy app
       password: "a third long random password"
     myapp:                       # a program: opens only what names it, such as a Copyparty folder
       password: "another long random password"
     hosts:                       # every host's alerts; ntfy also takes a token
       token: "tk_ and 29 letters or digits"
   ```

3. Name a new entry in each list that should let it in: [`app_users`](#decide-who-may-open-an-app), `copyparty_folders` or `ntfy_access`. Until then it opens nothing.
4. Deploy each app that takes the entry, on each host that runs it:

   ```bash
   just deploy tinyauth,copyparty,ntfy --limit pinas   # --limit: this host only; leave out an app the host does not run
   ```

A setting reads a secret from the entry by name: `"{{ vault_users.hosts.token }}"`. For a stack of your own, a vault entry can do the same: `vault_myapp_dav_password: "{{ vault_users.myapp.password }}"` is `${MYAPP_DAV_PASSWORD}` in its Compose file.

An entry with an `email` needs a name of lower-case letters, digits and `-` only; the deploy stops otherwise. A name written twice stops every command that reads the vault. Other [Tinyauth settings](https://tinyauth.app/docs/reference/configuration/) go in `tinyauth_config`, in the shape of Tinyauth's config file; a secret among them goes in the vault and is written as `"{{ vault_tinyauth_my_secret }}"`. Tinyauth reads one file, `config.yaml`, which the deploy writes; a `TINYAUTH_*` variable in its Compose file does nothing.

## Add two-factor codes

1. Make a secret:

   ```bash
   python3 -c "import base64, os; print(base64.b32encode(os.urandom(20)).decode())"   # 32 random base32 letters
   ```

2. Add `totp: "THE32LETTERSECRET"` to the person's `tinyauth_login` entry in `vault_users` and deploy `tinyauth`.
3. In an authenticator app, choose "enter a setup key" and paste the secret. The app's defaults (time-based, 6 digits, 30 seconds) are right.

Only the login page asks for the code, and only a `tinyauth_login` entry takes one. A provider login skips it.

## Add a provider login

1. Make an OAuth app at the provider. Its callback URL is the login page's address plus `/api/oauth/callback/github` (or `google`): `https://auth.pinas.example.com/api/oauth/callback/github` by default.
2. Put the client secret in the vault, and the client in the host's `vars.yml`:

   ```yaml
   tinyauth_config:
     oauth:
       providers:
         github:
           clientId: "the client id"
           clientSecret: "{{ vault_tinyauth_github_secret }}"
       autoRedirect: github   # optional: skip the login page and go straight to GitHub
   ```

3. Give each person who may sign in this way an `email` in `vault_users`, the address of their account at the provider, and deploy `tinyauth`. Apps see another user name for such a login ([Limits](#limits)). The user keeps a password too, which the login page still accepts.

A provider accepts any of its accounts, so the deploy lets in only the emails of the people in `vault_users`. It stops if no user has one, or if `tinyauth_config` sets a whitelist itself. Another provider (Pocket ID, Authentik, Keycloak) takes its own id in place of `github`, plus its URLs ([Tinyauth's guide](https://tinyauth.app/docs/guides/other-oauth/)).

## Let an app sign in through Tinyauth

For Gitea and Immich. The app's password login stays, so a Tinyauth problem does not lock you out. An app of your own becomes a client as [extending.md](./extending.md#choose-how-people-sign-in) describes.

1. Set `gitea_sso_enabled: true` or `immich_sso_enabled: true` in the host's `vars.yml`.
2. Check the vault has `vault_gitea_oidc_secret` or `vault_immich_oidc_secret` (`just setup pinas` fills in missing random secrets). Immich also needs `vault_immich_api_key`: [its README](../ansible/stacks/immich/README.md).
3. Deploy Tinyauth and the app together:

   ```bash
   just deploy tinyauth,gitea,immich --limit pinas   # Tinyauth learns the client, the app learns Tinyauth
   ```

4. Create each person's account in the app: neither app creates accounts on its own.
   - Immich finds the account by email: the user's `email`, otherwise `<user>@<the parent of the login page's name>` (`alice@pinas.example.com` by default).
   - Gitea asks, at the first Tinyauth sign-in, for an existing Gitea name and password, and links the two.

To change a secret, put the new value in the vault and run the same deploy. The deploy writes it into the app, so do not edit it there.

## Decide who may open an app

One list decides it, `app_users`, and it is closed by default. An app behind the login opens to the people it names there and to the people under `"*"`, who open every app, including ones added later. A person named nowhere can sign in and opens nothing. A host with `tinyauth` needs a `"*"` entry.

```yaml
# the host's vars.yml; in config/group_vars/all/vars.yml it serves every host that has no list of its own
app_users:
  "*": [you]                  # you open every app behind the login
  dozzle: [friend]            # friend opens Dozzle and nothing else
  myapp: [friend, partner]
```

The people are `vault_users` entries with `tinyauth_login: true`. An app is a stack's name, or a `caddy_sites` address that imports `tinyauth_forwarder`, written as it is there. A name that is neither is taken as an app you run yourself, `<name>.<private domain>`, so check the spelling: a misspelt stack opens nothing and stops nothing. An address that is a stack's own name (`http://dockge.<private domain>`) is that stack, so `dockge` in `app_users` covers both.

Then deploy Tinyauth:

```bash
just deploy tinyauth --limit pinas   # the rules
```

**Where the rule is applied:**

- **Apps behind the login** (Dozzle, Scrutiny, the backups page, the unlock page, your own with `tinyauth_forwarder`): Tinyauth refuses anyone the list leaves out, before the app sees the request. A GitHub or Google login counts as the user with that email.
- **Copyparty** is never in `app_users`. Its folders name its people, and with `copyparty_sso_enabled` the login page lets through those people and the `"*"` ones ([its README](../ansible/stacks/copyparty/README.md#sign-in-with-tinyauth)).
- **Apps that sign in through Tinyauth's OIDC** (your own stack, say): Tinyauth signs in any user, so whom the app lets in is the app's own setting.
- **Apps with their own accounts** (Gitea, Immich): whoever has an account there gets in, and `app_users` cannot name them. For a friend who only uses Immich, make the Immich account. To let them use its "Sign in with Tinyauth" button too, add a `vault_users` entry with `tinyauth_login: true` and name it nowhere.
- **Apps you run by hand or in Dockge** are named in `app_users` by the first part of their name (`blog` for `blog.pinas.example.com`), or say who may open them in their own labels ([Dockge](../ansible/stacks/dockge/README.md#give-a-stack-made-in-dockge-a-name-or-a-tile)).

The deploy stops, with a message that starts `Who may open what`, for a list without `"*"`; for a name that is no person; for an empty list; and for a named stack whose Compose files do not import `tinyauth_forwarder`.

The rules are part of Tinyauth's settings: with a new stack or site behind the login, deploy everything or [deploy caddy and tinyauth with it](../ansible/stacks/README.md#turn-a-stack-on).

## Put the login in front of a public name

Where a name opens is decided by DNS: a private name on the tailnet, a public one through the [tunnel](./web-access.md#publish-a-public-hostname). Who may open it is decided by [`app_users`](#decide-who-may-open-an-app), whichever way it is reached. The login only has to be able to see the name: its cookie goes to the names under the parent of the login page's one name. The shipped name, `auth.<private domain>`, covers the private names only. On a free Cloudflare plan a public name is one level under a zone (its certificate covers `*.example.com`, not `*.pinas.example.com`), so move the login page there too, named after the host. Its cookie then covers the whole zone, and one sign-in opens private and public names alike. The login page's name is its `caddy` label:

```yaml
# config/stacks/tinyauth/compose.pinas.yml
services:
  tinyauth:
    labels:
      caddy: http://auth-pi.example.com            # http://: Cloudflare ends the TLS. Its parent, example.com, holds every name behind the login
      homepage.href: https://auth-pi.example.com
```

```yaml
# config/host_vars/pinas/vars.yml
cloudflared_ingress:                                    # the tunnel hands both names to Caddy; Tinyauth serves its own
  - {hostname: auth-pi.example.com, service: "http://caddy:80"}
  - {hostname: myapp.example.com, service: "http://caddy:80"}
caddy_sites:                                            # an http:// site, because Cloudflare ends the TLS
  http://myapp.example.com: {import: tinyauth_forwarder, reverse_proxy: "myapp:8080"}
app_users:                                              # a caddy_sites address is an app of its own
  "*": [you]
  http://myapp.example.com: [alice]
```

```bash
just deploy caddy,tinyauth,cloudflared --limit pinas   # Caddy gets the site, Tinyauth the new address, Cloudflare the two hostnames
```

Deploy too each app that [signs in through Tinyauth](#let-an-app-sign-in-through-tinyauth), and change the callback URL of any [provider login](#add-a-provider-login): both follow the login page's name. Every device, on the tailnet too, then signs in on the public page.

A public page can be tried from anywhere. Tinyauth locks a user name for 5 minutes after 3 wrong passwords, about 860 guesses a day, so give every user a [code](#add-two-factor-codes) or a long random password from a password manager. A code also protects a password that leaks; a provider login brings the provider's own two-factor.

Point every public hostname under the cookie's domain at `http://caddy:80` with an `http://` site in `caddy_sites`, as above: a tunnel rule straight to a container skips Caddy, so that app would receive your session.

## Change how long a session lasts

In the host's `vars.yml`, then deploy `tinyauth`:

```yaml
tinyauth_config:
  auth:
    sessionExpiry: 604800         # seconds you can stay away before signing in again; each visit pushes it out
    sessionMaxLifetime: 2592000   # optional, no smaller: a session ends at this age whatever the visits
```

## Log everyone out

Sessions are a database in the folder Tinyauth mounts at `/data`, which a deploy keeps. On the host:

```bash
docker stop tinyauth    # nothing writes the database while you delete it
sudo rm /mnt/fast/appdata/tinyauth/tinyauth.db   # keep the oidc folder beside it, whose keys Gitea and Immich check sign-ins with
docker start tinyauth
```

## Limits

- **One cookie domain.** A browser sends Tinyauth's cookie only to names under the parent of the login page's name, so every name behind the login is there. Caddy removes it from every site's requests, `caddy_sites` included, but a site from labels you write yourself needs `caddy.import: tinyauth_forwarder` or `strip_login_cookie` ([extending.md](./extending.md#choose-how-people-sign-in)). A server under that domain that Caddy does not serve receives it: with the login page one level under a zone, keep that zone for your own. Each host's login page has its own cookie name, so hosts in one zone do not log each other out.
- **A public login page is seen by Cloudflare.** Cloudflare ends the TLS of every public name, so it sees the passwords and codes typed there.
- **A public login page signs in through Cloudflare.** The tunnel carries every sign-in, also for a private name or the unlock page. That adds little: a private name already needs the internet, for its DNS record in Cloudflare and for the tailnet. A device already signed in keeps its session, which Caddy checks with Tinyauth on the host; `just unlock <host>` works over SSH ([encryption.md](./encryption.md#unlock-after-a-boot)).
- **Made-up emails follow the cookie domain.** A user without an `email` gets `<user>@<cookie domain>`; moving the login page changes it, and Immich, which matches accounts by email, then sees a new person.
- **Clients that cannot show a web page** (phone apps, git, WebDAV, webhooks) get a 401 from a name behind the login. Such an app keeps its own login on the `stacks` network, as Gitea and Immich do.
- **Apps run by hand or in Dockge share a network.** Behind the login they join `tinyauth-apps` ([Dockge](../ansible/stacks/dockge/README.md#give-a-stack-made-in-dockge-a-name-or-a-tile)), so they can reach each other; none of the deploy's stacks is on it. A compose file you run can also claim any name, `tinyauth` included, on a network it shares with Caddy: run only compose files you trust.
- **No recovery codes.** For a lost phone, delete the user's `totp` line, deploy, and enrol with a new secret. Keep the vault password somewhere other than the phone.
- **One person, several names.** A password login gives apps the entry's name. A provider login gives them the name at the provider: the GitHub login name, or for Google, which sends none, the email with `_` for `@` (`alice_example.com`). The two match only for a user named after a GitHub login of lower-case letters, digits and `-`. To Immich and Gitea another name, or a renamed user, is another person until you link the account by hand. Never give an `email` to someone whose provider login name equals another entry's name: they would be that user in every app.
- **Provider emails are not checked.** A provider where anyone may register any address lets anyone in.

## If it breaks

### The names behind the login do not open

Tinyauth is down, and Caddy lets nothing past without its answer. Find out why, then deploy it again:

```bash
docker ps -a --filter name=tinyauth    # on the host: running, restarting or stopped?
docker logs tinyauth                   # why
just deploy tinyauth --limit pinas     # on the laptop
```

Meanwhile, an app with a host port opens at `http://pinas:<port>` with its own login ([which apps](./web-access.md#choose-how-to-expose-an-app)), `just tunnel pinas dozzle 8080` opens any other ([how](./web-access.md#reach-an-app-without-caddy-or-the-login)), and `just unlock pinas` stands in for the unlock page.

### A signed-in user is refused an app

Tinyauth has no rule that lets the user into that name.

- `app_users` names the user neither for the app nor under `"*"` ([Decide who may open an app](#decide-who-may-open-an-app)).
- The stack or site is new and `caddy` and `tinyauth` were not deployed since: deploy `caddy,tinyauth`.
- A stack made in Dockge has no `tinyauth.apps.<name>.users.allow` label, or `<name>` is not the first part of its private name.
