# Login

[Tinyauth](https://tinyauth.app/docs/about/) gives a server one login page for its apps. To use it, add `tinyauth` to the server's `stacks`, before any app that signs in through it. It needs the `caddy` stack and a [private domain](./web-access.md#give-the-host-a-private-domain). `just settings tinyauth` lists its settings.

## How it works

```mermaid
sequenceDiagram
  participant B as Browser
  participant C as Caddy
  participant T as Tinyauth
  participant A as App
  B->>C: open dozzle.pinas.example.com
  C->>T: may this request pass?
  T-->>B: no, sign in at auth.pinas.example.com first
  B->>T: name and password
  T-->>B: session cookie
  B->>C: the same request, with the cookie
  C->>T: may this request pass?
  T-->>C: yes, this is alice
  C->>A: the request, with alice's name in a header
```

An app with no rule in [`app_users`](#decide-who-may-open-an-app) is closed to everyone. Each app behind the login has a [network that only Caddy shares](./apps.md#choose-how-people-sign-in), and Caddy removes Tinyauth's cookie before it passes a request on, so an app can't use your session to open the others.

Each server runs its own Tinyauth, so you sign in once per server.

## Add a user or change a password

All logins for Tinyauth, Copyparty and ntfy are in one list, `vault_users`, in the vault that every server shares. An entry holds a name and its password. It opens nothing until a server's `vars.yml` names it:

| Where the person signs in | Their entry | Name it in |
|---|---|---|
| The login page | Has `tinyauth_login: true` | [`app_users`](#decide-who-may-open-an-app), or `copyparty_folders` for [Copyparty's web page](../ansible/stacks/copyparty/README.md#sign-in-with-tinyauth) |
| Copyparty itself: a WebDAV client, or its port | Only a password | [`copyparty_folders`](../ansible/stacks/copyparty/README.md#folders-and-logins) |
| ntfy itself: the phone app | Only a password | [`ntfy_access`](./alerts.md#run-your-own-ntfy-server) |

A WebDAV client and the ntfy app can't show the login page, so each needs an entry of its own. `just setup` creates `you`, `you-dav` and `you-phone`, and `ntfy_alerts` for sending alerts.

1. Open the shared vault:

   ```bash
   just edit vault --all
   ```

2. Add or change an entry under `vault_users`:

   ```yaml
   vault_users:
     alice:                       # for the login page
       password: "a long random password"
       tinyauth_login: true
       email: alice@example.com   # optional: passed to apps, and used to match a GitHub or Google login
     alice-dav:                   # for a WebDAV client
       password: "a second long random password"
   ```

3. If the entry is new, say what it may open. Name it in `app_users` for the login page, in `copyparty_folders` for Copyparty, or in `ntfy_access` for ntfy. For example:

   ```yaml
   app_users:
     "*": [you]
     myapp: [alice]   # alice may open myapp
   ```

4. Deploy the apps that use the entry, on each server that runs them:

   ```bash
   just deploy tinyauth,copyparty,ntfy --limit pinas   # leave out an app this server does not run
   ```

5. Give the person's device [a way to reach the apps](./web-access.md#reach-an-app-from-a-device-off-the-tailnet), usually Tailscale.

If you write a name twice, commands that read the vault stop with `Found duplicate mapping key`. Merge the two entries.

A new password doesn't sign anyone out of the login page. If somebody else may know the old one, [log everyone out](#log-everyone-out) as well.

To remove a person, take their name out of `app_users`, `copyparty_folders`, `copyparty_drives_access` and `ntfy_access` in every `vars.yml`, and delete their entries from `vault_users`. Then deploy `tinyauth`, `copyparty` and `ntfy` **on every server that runs them**. The person keeps access to a server that you leave out. The deploy also ends their session on the login page. If a setting still has a name that is not in the vault, the deploy stops and tells you which. An account in Gitea or Immich is separate: delete it in the app.

An app of your own can [use an entry's password](./apps.md#what-a-compose-file-can-use) too.

## Add two-factor codes

1. Make a secret:

   ```bash
   python3 -c "import base64, os; print(base64.b32encode(os.urandom(20)).decode())"   # 32 random base32 letters
   ```

2. Add it to the person's entry in `vault_users`, and deploy `tinyauth`:

   ```yaml
   vault_users:
     alice:
       password: "a long random password"
       tinyauth_login: true
       totp: "THE32LETTERSECRET"
   ```

3. In an authenticator app, choose "enter a setup key" and paste the secret. Leave the app's other options as they are.

There are no recovery codes. If a phone is lost, replace the secret in the vault, deploy, and add the new one to the new phone. Keep the vault password somewhere other than that phone.

## Add a provider login

People can also sign in to the login page with a GitHub or Google account.

Before you use this, know that:

- **The two-factor code in `vault_users` is not asked for.** The provider's own applies instead.
- **Apps may see another user name.** They get the GitHub user name, or for Google the email with `_` for `@`. Gitea and Immich then see a new person until you link the accounts. If someone's GitHub name equals the name of another entry in `vault_users`, that person would be taken for the other one in every app, so don't give them an `email`.
- **The provider must check email addresses.** With one that lets people register any address, anyone could get in.

1. Make an OAuth app at the provider. Its callback URL is `https://auth.pinas.example.com/api/oauth/callback/github` for GitHub, and `https://auth.pinas.example.com/api/oauth/callback/google` for Google.
2. The provider then shows a client ID and a client secret. Put the secret in the vault as `vault_tinyauth_github_secret`, and the ID in the server's `vars.yml`:

   ```yaml
   tinyauth_config:
     oauth:
       providers:
         github:
           clientId: "the client ID"
           clientSecret: "{{ vault_tinyauth_github_secret }}"
       autoRedirect: github   # optional: skip the login page and go straight to GitHub
   ```

   For Google, write `google` in place of `github` everywhere here, also in the secret's name: `vault_tinyauth_google_secret`.

3. In `vault_users`, give each person who may sign in this way the `email` of their account at the provider. The deploy lets in only these addresses, and stops if there are none.
4. Deploy `tinyauth`.

Other providers, such as Pocket ID or Authentik, work too: see [Tinyauth's guide](https://tinyauth.app/docs/guides/other-oauth/).

## Let an app sign in through Tinyauth

This adds a "Sign in with Tinyauth" button to Gitea or Immich. Their password login stays, so you can still get in when Tinyauth is down. For an app of your own, see [apps.md](./apps.md#2-a-sign-in-with-tinyauth-button).

1. Turn it on in the server's `vars.yml`, for the apps you want:

   ```yaml
   gitea_sso_enabled: true
   immich_sso_enabled: true
   ```

2. Check that the vault has `vault_gitea_oidc_secret` or `vault_immich_oidc_secret`. `just setup pinas` adds a missing one.

   Immich needs one more secret, an API key that you make by hand. The deploy sets up the button from inside the app: Gitea has a command for that, but Immich accepts these settings only from an admin with a key. As an admin in Immich, create a key that has only the permissions `systemConfig.read` and `systemConfig.update`, and put it in the server's vault:

   ```yaml
   vault_immich_api_key: "the key that Immich shows"
   ```

3. Deploy Tinyauth and the app together:

   ```bash
   just deploy tinyauth,gitea,immich --limit pinas
   ```

4. Create an account in the app for each person, because the button only signs in to an account that exists:
   - Immich finds the account by its email address. That is the person's `email` in `vault_users`, or `alice@pinas.example.com` if there is none.
   - Gitea asks for the Gitea name and password the first time, and links the two accounts.

**To remove the button**, set the app's `_sso_enabled` setting to `false` and deploy `tinyauth` and the app. Tinyauth then refuses these sign-ins, but the button stays, because both apps keep it in their own database. Switch it off there too:

- **Gitea:** under **Site Administration → Identity & Access → Authentication Sources**, open `tinyauth` and untick **This Authentication Source is Activated**. If you want the button back later, tick it again.
- **Immich:** turn OAuth off under **Administration → Settings → Authentication**.

## Decide who may open an app

`app_users` says who may open each app behind the login. Set it in the server's `vars.yml`, or in `config/group_vars/all/vars.yml` for every server without a list of its own:

```yaml
app_users:
  "*": [you]                  # opens every app behind the login, also ones you add later
  dozzle: [friend]            # opens only Dozzle
  myapp: [friend, partner]
```

Then deploy `tinyauth`. The people are entries in `vault_users` with `tinyauth_login: true`, and `"*"` must name at least one. Someone you name nowhere can sign in, but can't open anything.

Be careful with `"*"`. It includes apps such as Dockge, which can control everything on the server.

On the left, write the stack's name, or an address exactly as it stands in [`caddy_sites`](./web-access.md#add-a-name-of-your-own). Check the spelling: a wrong name gives no error, because it could be an app you [run in Dockge](../ansible/stacks/dockge/README.md#give-a-stack-made-in-dockge-a-name-or-a-tile) or by hand. `just facts dozzle` shows who may open an app.

Don't list Copyparty, Gitea, Immich or an app with a "Sign in with Tinyauth" button here. Copyparty's [folders](../ansible/stacks/copyparty/README.md#folders-and-logins) name its people, and the others let in whoever has an account in the app. To use the button, the person also needs an entry in `vault_users` with `tinyauth_login: true`.

## Put the login in front of a public name

To put the login in front of an app that you publish on the internet, move the login page to a public name as well. A browser sends Tinyauth's cookie only to names that share the login page's parent. A public name on a free Cloudflare plan has to be directly under your domain, such as `myapp.example.com`, so the login page has to be there too, at `auth-pinas.example.com`. Private names keep working.

Before you do this, know that:

- **Anyone on the internet can then try passwords.** Tinyauth locks a name for 5 minutes after 3 wrong ones. Give every user a long random password or a [two-factor code](#add-two-factor-codes).
- **Every public name under the domain must go through Caddy.** The browser sends your Tinyauth session to every name under the domain, and Caddy removes it before the request reaches an app. If the tunnel leads straight to an app, that app receives your session. So if an app with its own login is already public, change it too. For Immich, change its `service` in `cloudflared_ingress` to `http://caddy:80`, and add this to `caddy_sites`:

  ```yaml
  http://photos.example.com: {reverse_proxy: "immich_server:2283"}
  ```

  A web server that somebody else runs under the domain would also receive the session, so use a domain that is only yours.
- **Cloudflare can see the passwords and codes typed on the page.** New sign-ins also need Cloudflare to be up, even for private names. Devices that are signed in already are not affected, and neither is `just unlock`.
- **Users without an `email` get a new made-up one**, such as `alice@example.com`. Immich finds people by email, so set `email` in `vault_users` to the address Immich has.

1. Change the login page's address. If you have several servers, give each its own:

   ```yaml
   # config/stacks/tinyauth/compose.pinas.yml
   services:
     tinyauth:
       labels:
         caddy: http://auth-pinas.example.com            # http, because Cloudflare handles the https part
         homepage.href: https://auth-pinas.example.com
   ```

2. Send both names through the tunnel to Caddy, and tell Caddy about the app:

   ```yaml
   # config/host_vars/pinas/vars.yml
   cloudflared_ingress:
     - {hostname: auth-pinas.example.com, service: "http://caddy:80"}
     - {hostname: myapp.example.com, service: "http://caddy:80"}
   caddy_sites:
     http://myapp.example.com: {import: tinyauth_forwarder, reverse_proxy: "myapp:8080"}
   app_users:
     "*": [you]
     http://myapp.example.com: [alice]
   ```

3. Deploy. Add `gitea` and `immich` to the list if they sign in through Tinyauth, and `homepage` if you run it, so that its tile has the new address:

   ```bash
   just deploy caddy,tinyauth,cloudflared --limit pinas
   ```

   If Gitea signs in through Tinyauth, run `docker restart gitea` on the server afterwards. Until then its button opens the old address.

4. If you use a [provider login](#add-a-provider-login), change its callback URL to the new address. In your own apps with a "Sign in with Tinyauth" button, change the provider's address to `https://auth-pinas.example.com` and deploy them. A [`shared_` setting](./apps.md#what-a-compose-file-can-use) holds it for all of them.

To go back to a private login page:

1. Delete `config/stacks/tinyauth/compose.pinas.yml`. If it also has other changes of yours, delete only the two labels.
2. In the server's `vars.yml`, delete the lines for `auth-pinas.example.com` and `myapp.example.com`. If `cloudflared_ingress` or `caddy_sites` has no entries left, delete that line too. Keep `"*"` in `app_users`, because the deploy stops without it.
3. Deploy `caddy,tinyauth,cloudflared`, with `gitea`, `immich` and `homepage` if you run them, then restart Gitea. The deploy stops if a public name is still behind the login.
4. If you changed a provider's callback URL, or the provider's address in your own apps, change it back.

The two public names then answer 404. [Delete their DNS records](./web-access.md#limits) in Cloudflare's dashboard.

## Change how long a session lasts

You stay signed in for two weeks after your last visit. To change that, set it in the server's `vars.yml` and deploy `tinyauth`:

```yaml
tinyauth_config:
  auth:
    sessionExpiry: 604800         # in seconds; every visit extends it
    sessionMaxLifetime: 2592000   # optional, at least sessionExpiry: sign in again after this long, however often you visit
```

`tinyauth_config` takes any of [Tinyauth's settings](https://tinyauth.app/docs/reference/configuration/), in the shape of its config file. Its `TINYAUTH_*` environment variables have no effect here.

## Log everyone out

Do this when somebody else may have a signed-in device, such as a lost laptop. If they may know the password too, [change it](#add-a-user-or-change-a-password) first. Then delete Tinyauth's session database on the server. `/mnt/fast` stands for the drive with the role `fast`:

```bash
docker stop tinyauth
sudo rm /mnt/fast/appdata/tinyauth/tinyauth.db   # leave the oidc folder beside it: Gitea and Immich rely on its keys
docker start tinyauth
```

Everyone has to sign in again. Users, passwords and two-factor codes stay, because they come from the vault.

## Limits

- **Phone apps, git, WebDAV and webhooks can't use the login page.** They get error 401 from an app behind the login. Give such an app [its own login](./apps.md#3-the-apps-own-login) instead. The exception is a program that sends a name and password with every request (basic authentication): it gets in as a user of the login page who has no two-factor code.
- **Only run Compose files you trust.** One that joins a network Caddy is on can claim any name there, even Tinyauth's.

## If it breaks

### The names behind the login do not open

Tinyauth is probably down. Caddy lets nobody through without its answer. Look for the cause, then deploy it again:

```bash
docker ps -a --filter name=tinyauth    # on the server: is it running?
docker logs tinyauth                   # on the server: why not?
just deploy tinyauth --limit pinas     # on the laptop
```

Until then, use [an SSH tunnel](./web-access.md#reach-an-app-without-caddy-or-the-login), the app's port if it has one, or `just unlock pinas` for encrypted folders.

### A signed-in user is refused an app

No rule lets this person open it. Check these:

- `app_users` names the person for the app or under `"*"`, and `tinyauth` was deployed after the change.
- If the app or its address is new, `caddy` and `tinyauth` were deployed after you added it.
- If the app was made in Dockge, it has a [`tinyauth.apps.<name>.users.allow` label](../ansible/stacks/dockge/README.md#give-a-stack-made-in-dockge-a-name-or-a-tile), and `<name>` is the first part of its address.
