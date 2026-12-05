# Web addresses and the login

How apps get `https://` names (Caddy), public hostnames (Cloudflare Tunnel) and a login (Tinyauth). Each setting named here is explained in `ansible/roles/stacks/defaults/main.yml` (`just settings caddy` prints them).

## Web addresses and HTTPS

An app with a host port opens at `http://<host>:<port>` anywhere on your tailnet, which already encrypts the traffic. For `https://` names, run the `caddy` stack with a private domain ([below](#names-for-apps)). Caddy passes each name to its container, and [caddy-docker-proxy](https://github.com/lucaslorentz/caddy-docker-proxy) builds its config from labels in each app's `compose.yml`:

```yaml
labels:
  caddy: ${CADDY_HOST:?}                # the name, e.g. myapp.pi.example.com (set in the stack's .env.j2)
  caddy.reverse_proxy: myapp:8000       # container name and the port it listens on inside the container
  caddy.import: tinyauth_forwarder      # optional: puts the name behind the login
```

Caddy sees a container only on the networks it joins: `services` (apps with their own login), `tinyauth-apps` (apps whose only login is Tinyauth) and `tinyauth-admin` (Dockge alone).

<details>
<summary>The image, and when a name does not work</summary>

- **Image:** built on the host (`Dockerfile`; versions in `compose.yml.j2`). The first build takes 20+ minutes on a small host.
- **Ports:** Caddy listens on 80 and 443 of the host. A host that serves on 443 through `tailscale serve` needs `sudo tailscale serve reset` first (Tailscale keeps those settings across reboots).
- **A name does not work:** read the config Caddy built: `docker exec caddy cat /config/caddy/Caddyfile.autosave`. The container must be on one of the three networks above.
- **Label syntax:** dots nest, and `caddy_0`, `caddy_1` give one container several sites ([reference](https://github.com/lucaslorentz/caddy-docker-proxy#labels-to-caddyfile-conversion)).

</details>

### Names for apps

For `https://<app>.pi.example.com` with a Let's Encrypt certificate, on the tailnet only. In `config/host_vars/<host>/vars.yml`:

```yaml
stacks: [caddy, tinyauth, homepage]
caddy_private_domains: [pi.example.com]
```

It also needs the domain's zone in `cloudflare_zones`, both Cloudflare tokens in the vault, and the host on the tailnet. Then:

```bash
just deploy caddy --limit pi   # --limit: this host only
```

- **Which names:** each stack names itself (`dozzle.pi.example.com`); `gitea_subdomain`, `immich_subdomain` and `tinyauth_subdomain` change three. Other names answer 404.
- **More than one private domain:** apps with their own login (Gitea, Immich, ntfy, Copyparty without single sign-on) get a name under each. Apps behind the login use the first only: the login's cookie covers one domain.
- **Short name:** `http://pi` redirects to `https://pi.example.com`. `pi` is the host's inventory name, so make it its MagicDNS short name.

<details>
<summary>DNS records, certificates and the two tokens</summary>

- **DNS:** each deploy keeps two DNS-only A records, `pi.example.com` and `*.pi.example.com`, pointing at the host's Tailscale address (`tailscale ip -4`). The plan prints first, also in `just preview`.
- **Ownership:** every record carries the comment `managed by simple-nas, caddy <host>`. A record without it stops the deploy; one with it whose domain left the list is deleted.
- **Removing:** set `caddy_private_domains: []`, deploy `caddy` (that deletes the records), then take `caddy` out of `stacks` and run `just remove <host> caddy`.
- **Certificates:** one wildcard certificate per private domain, through the DNS challenge (a DNS record proves you own the domain, so no port is opened). Public certificate logs show only `*.pi.example.com`.
- **Two tokens:** `vault_caddy_dns_api_token` reaches the host (in Caddy's `.env`, mode 0600). Give it only `Zone:DNS:Edit` on that zone. `vault_cloudflared_api_token` also edits tunnels and stays on your computer.

</details>

### Names of your own

`caddy_sites` adds sites to Caddy, as address: {Caddy directive: arguments}. Use it to put an app at the root of the domain, or for a redirect:

```yaml
caddy_sites:
  pi.example.com: {import: tinyauth_forwarder, reverse_proxy: "homepage:3000"}   # the start page at the bare domain
  gh.pi.example.com: {redir: "https://github.com{uri}"}                          # gh.pi.example.com/owner/repo opens GitHub
homepage_host: pi.example.com   # Homepage answers only on its own name and this one
```

- A name under a private domain gets a certificate. `reverse_proxy` takes `container:port`.
- `import: tinyauth_forwarder` puts the name behind the login. The deploy stops if the host has no `tinyauth` stack or no private domain: Caddy would reject its whole config and every name would stop working.
- A value is one string. `{uri}` takes single braces; write `$` as `$$`.
- Gitea and ntfy build links from a base URL, so change that too (`gitea_root_url`, `ntfy_base_url`).

## Public hostnames (Cloudflare)

A public hostname is one entry in the host's `cloudflared_ingress`, served through a [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/) (no router port). Any host can run one: add `cloudflared` to its `stacks`.

```yaml
cloudflared_ingress:
  - hostname: photos.example.com
    service: "http://immich_server:2283"   # container name and port, on the services network
```

```bash
just deploy cloudflared --limit pi   # creates the tunnel if missing, sets its rules and DNS
```

- **Settings:** `cloudflare_zones` (each hostname must be in exactly one), `vault_cloudflared_api_token` (`Zone:DNS:Edit` on the zones and `Account:Cloudflare Tunnel:Edit`) and `vault_cloudflared_account_id`.
- **One host per hostname:** the deploy stops if another host's `cloudflared_ingress` has it.
- **Only `hostname` and `service`** per entry; no `path`. A hostname not listed gets 404.
- **What it reaches:** the tunnel sits on the `services` network only, so it cannot reach an app whose only login is Tinyauth (Dozzle, Scrutiny, Dockge and the like). Point an entry at an app with its own login; Cloudflare ends the TLS, so it gets `http`.
- **Immich and Gitea:** a public name also goes in `immich_extra_origins` or `gitea_root_url`.
- **Remotely managed:** the rules live at Cloudflare, set through its API from your computer. The host holds only the tunnel token.

### DNS records

Each hostname gets a proxied CNAME to `<tunnel id>.cfargotunnel.com`, with the comment `managed by simple-nas, tunnel <tunnel name>`, which marks it as this deploy's own. The plan prints first, also in `just preview`.

<details>
<summary>What the deploy does to each kind of record</summary>

| Record | What the deploy does |
|---|---|
| Listed, points at this tunnel | Keeps it (adds the comment if missing) |
| Listed, has the comment or points at a deleted tunnel | Points it at this tunnel |
| Listed, points at another tunnel that exists, or is another type (A, MX, TXT), or has a second record beside it | Stops and names it. Delete it in the Cloudflare dashboard (DNS) if unused |
| Not listed, has the comment or points at this tunnel | Deletes it (also a hostname added in the Zero Trust dashboard) |
| Not listed, points at a deleted tunnel, no comment | Only lists it in the plan. Delete it in the dashboard |

To stop the tunnel and drop its records: set `cloudflared_ingress: []`, deploy `cloudflared`, then take it out of `stacks` and run `just remove <host> cloudflared`. The empty tunnel stays in the dashboard (Zero Trust, Networks, Tunnels) until you delete it there.

</details>

### Changing or replacing a tunnel

The tunnel is found by name: `cloudflared_tunnel_name`, default `<host>-tunnel`. Set it to keep a tunnel with another name.

- **Name change** (the host's name in the inventory, or `cloudflared_tunnel_name`): the next deploy creates a tunnel under the new name. The records still point at the old tunnel, which exists, so the deploy stops and names them. Delete the old tunnel in the dashboard (Zero Trust, Networks, Tunnels) and deploy again: the records move and the host gets the new token. The public hostnames are down in between.
- **A locally managed tunnel with that name:** the deploy stops, because its rules live in a file on the host. Use the tunnel's migrate option in the dashboard and deploy again, or delete the tunnel (the public hostnames are offline until the next deploy creates a new one).

## Users and passwords

[Tinyauth](https://tinyauth.app/docs/about/) is a small login page. Caddy asks it about every request to a name that imports `tinyauth_forwarder` (forward auth). A browser without a session goes to `https://auth.<first private domain>`; a script or phone app gets a 401. Each host runs its own Tinyauth: a login on one host does not sign you in on another, and an app uses the Tinyauth on its own host.

It needs `caddy` with a private domain. Add `tinyauth` to the host's `stacks`, before any app that signs in through it, and make the users:

1. Open the vault:

   ```bash
   just edit vault               # users every host shares
   just edit vault --host pi     # or users of this host only, which replace the shared list
   ```

2. Add an entry to `vault_tinyauth_users` (shape in `config.example/group_vars/all/vault.yml`):

   ```yaml
   vault_tinyauth_users:
     - name: alice
       password: "a long random password"
       email: alice@example.com   # optional: the address apps see; the name is then lower-case letters, digits and - only
   ```

3. Deploy: `just deploy tinyauth --limit pi`. Change a password the same way.

Other [Tinyauth settings](https://tinyauth.app/docs/reference/configuration/) go in `tinyauth_environment`; a secret among them goes in the vault, named as `"{{ vault_my_secret }}"`.

<details>
<summary>Why the vault holds plain passwords</summary>

Tinyauth wants bcrypt hashes, so the deploy hashes the passwords into Tinyauth's `.env` (mode 0600), with a fixed salt so an unchanged password gives an unchanged file.

</details>

## Two-factor codes (TOTP)

Tinyauth asks a user with a `totp` secret for a six-digit code after the password.

1. Make a secret:

   ```bash
   python3 -c "import base64, os; print(base64.b32encode(os.urandom(20)).decode())"   # 32 random base32 letters
   ```

2. Add `totp: "THE32LETTERSECRET"` to that user in `vault_tinyauth_users` and deploy `tinyauth`.
3. In an authenticator app, choose "enter a setup key" and paste the secret. The defaults (time-based, 6 digits, 30 seconds) are right.

- **Lost phone:** there are no recovery codes. Delete the user's `totp` line, deploy, and enrol again with a new secret. Keep the vault password somewhere other than the phone.
- **GitHub and Google logins** skip the code: the second factor belongs to the password user.

## Sign in with GitHub, Google or another OpenID Connect provider

1. Make an OAuth app at the provider. Its callback URL is `https://auth.<first private domain>/api/oauth/callback/github` (or `google`; [Tinyauth's docs](https://tinyauth.app/docs/)).
2. Put the client secret in the vault, and the client in the host's `vars.yml`:

   ```yaml
   tinyauth_environment:
     TINYAUTH_OAUTH_PROVIDERS_GITHUB_CLIENTID: "the client id"
     TINYAUTH_OAUTH_PROVIDERS_GITHUB_CLIENTSECRET: "{{ vault_tinyauth_github_secret }}"
     TINYAUTH_OAUTH_AUTOREDIRECT: github   # optional: skip the login page and go straight to GitHub
   ```

3. Give each person who may sign in this way an `email` in `vault_tinyauth_users`, and deploy `tinyauth`.

- **Who may sign in:** a provider accepts any of its accounts, so the deploy lets in only the emails of the users in `vault_tinyauth_users`. It stops if no user has an email, or if `tinyauth_environment` sets a whitelist itself.
- **Another provider** (Pocket ID, Authentik, Keycloak) takes another id in place of `GITHUB`, plus its URLs ([guide](https://tinyauth.app/docs/guides/other-oauth/)).
- **Same name:** name the user after their GitHub login, so the password login and the GitHub login give apps the same name ([One person, several names](#one-person-several-names)). Do not give an `email` to someone whose GitHub login equals another user's name: they would become that user in every app.
- **Trust:** Tinyauth does not check a provider's emails, so a provider where anyone may register any address lets anyone in.

## Sign in with Tinyauth (OIDC)

OpenID Connect (OIDC): the app sends your browser to Tinyauth, which tells the app who you are. Gitea and Immich keep their own accounts and add a "Sign in with Tinyauth" button; the password login stays, so a Tinyauth problem does not lock you out.

1. Set `gitea_sso_enabled: true` or `immich_sso_enabled: true` in the host's `vars.yml`. `tinyauth` must come before the app in `stacks`.
2. Check the vault has `vault_gitea_oidc_secret` or `vault_immich_oidc_secret`; `just setup <host>` fills in missing random secrets. Immich also needs `vault_immich_api_key` ([Immich's README](../ansible/stacks/immich/README.md)).
3. Deploy Tinyauth and the app together:

   ```bash
   just deploy tinyauth,gitea,immich --limit pi   # Tinyauth learns the client, the app learns Tinyauth
   ```

To change a secret, put a new value in the vault and run the same deploy; the deploy writes it to the app, so do not edit it there.

**First sign-in:** neither app creates accounts on its own, so an admin creates each account first.

- **Immich** finds the account by email: the user's `email` in `vault_tinyauth_users`, otherwise an address Tinyauth makes from the name and the private domain. Immich sends the address it was opened at, so a tunnel hostname goes in `immich_extra_origins`. Turning `immich_sso_enabled` off leaves the sign-in block in Immich; clear it under Administration > Settings > Authentication.
- **Gitea** asks, on the first Tinyauth sign-in, for an existing Gitea user name and password and links the two. Gitea's Tinyauth sign-in works on `gitea_root_url`'s name only; its password login works on every name.

<details>
<summary>How a stack becomes a client</summary>

A stack in `stacks` with an `oidc-client.yml.j2` (`name`, `secret`, `redirect_uris`) is a Tinyauth client; its client id is the stack's name. See `ansible/stacks/gitea/oidc-client.yml.j2`. The redirect URIs must match the app's exactly. The issuer is `https://auth.<first private domain>`. A container on the `services` network reaches that name through Caddy, which answers it there.

</details>

## Protect an app of your own

For a stack of your own in `config/stacks/<name>/` ([adding one](./extending.md)). It needs the `caddy` and `tinyauth` stacks on the same host. An app with no login of its own sits on the network only Caddy shares, and publishes no host port, which would skip the login:

```yaml
# config/stacks/myapp/compose.yml
services:
  myapp:
    image: example/myapp:1.2.3
    container_name: myapp
    restart: unless-stopped
    networks: [login]                    # no `ports:`
    labels:
      caddy: ${CADDY_HOST:?}
      caddy.import: tinyauth_forwarder   # the login
      caddy.reverse_proxy: myapp:8000

networks:
  login:
    name: ${LOGIN_NETWORK:?}
    external: true
```

```jinja
{# config/stacks/myapp/.env.j2: refuses to render without the login, rather than leave the app open #}
LOGIN_NETWORK={{ login_network }}
CADDY_HOST={{ ('myapp.' ~ caddy_private_domains[0]) if tinyauth_enabled | bool and caddy_enabled | bool and caddy_private_domains | length > 0
              else undef(hint='myapp has no login of its own: it needs Caddy, Tinyauth and a caddy_private_domains entry.') }}
```

Deploy it; in a private browser window the name shows the Tinyauth login.

The app gets the user in the `Remote-User`, `Remote-Name`, `Remote-Email` and `Remote-Groups` headers. If it also has its own login, take the first option that fits:

1. **It speaks OpenID Connect:** make it a client ([above](#sign-in-with-tinyauth-oidc)), put it on the `services` network, and drop `caddy.import`.
2. **It trusts a proxy's user header** (Dozzle): it takes the name from `Remote-User`. Only Caddy may reach it, which the login network ensures.
3. **Its login can be switched off** (Dockge): switch it off. Every user then shares one app account.
4. **Its login is optional** (Homepage): leave it unset.
5. **Nothing fits:** keep the app's own login and sign in twice.

Clients that cannot use a web page (phone apps, git, WebDAV, webhooks) get a 401. For those, drop `caddy.import` and keep the app's own login on the `services` network, as Gitea and Immich do.

## Reach a protected service from outside the tailnet

The session cookie covers the first private domain. A public name on another domain cannot share it. Options, best first:

1. **Tailscale on the device.** Nothing to change.
2. **Publish the names through Caddy, under the private domain.** Point the tunnel at Caddy, and publish the login page too, since a browser with no session goes there. Cloudflare ends the TLS, so the sites are `http://`:

   ```yaml
   stacks: [caddy, tinyauth, cloudflared, dockge]
   cloudflared_ingress:
     - {hostname: dockge.pi.example.com, service: "http://caddy:80"}
     - {hostname: auth.pi.example.com, service: "http://caddy:80"}
   caddy_sites:
     http://dockge.pi.example.com: {import: tinyauth_forwarder, reverse_proxy: "dockge:5001"}
     http://auth.pi.example.com: {reverse_proxy: "tinyauth:3000"}
   ```

   Then `just deploy caddy,cloudflared --limit pi`. This puts the login page on the internet: give every user a `totp` secret first ([above](#two-factor-codes-totp)).
3. **The app's own login, through the tunnel:** an entry pointing at the container, for an app that has a login ([Public hostnames](#public-hostnames-cloudflare)).

## Who may use what

Every user in `vault_tinyauth_users` (and every GitHub or Google login with one of their emails) gets past the login; Tinyauth holds no per-app rules. A limit comes from the app itself:

| App | Who gets in |
|---|---|
| Behind the login, no login of its own (Dozzle, Scrutiny, Homepage, Dockge, the Garage web UI, the unlock page) | Every Tinyauth user |
| The backup viewer (`backups`) | The users in `backup_viewer_users` (default: the first user). It checks `Remote-User` |
| Gitea and Immich | Whoever has an account there; a Tinyauth login creates none |
| Copyparty with `copyparty_sso_enabled` | Every Tinyauth user opens the page; folder access comes from `copyparty_folders` and `vault_copyparty_accounts` |
| A stack of your own that reads `service_users` | The users listed for it |

`service_users` names, per stack, the Tinyauth users the app lets in:

```yaml
service_users:     # config/group_vars/all/vars.yml, or a host's vars.yml
  myapp: [alice, bob]
```

Only an app that reads the list can enforce it: the stack's `.env.j2` passes `service_users.myapp` to the app (as an OIDC allow list, or a list it checks `Remote-User` against). No shipped stack reads it. The `tinyauth` deploy stops for a name not in `vault_tinyauth_users`, a key that is no stack, an empty list (that would leave the app open), or a stack on this host whose `.env.j2` does not read its entry, since that list would protect nothing.

## One person, several names

<details>
<summary>When one person has a password and a GitHub login</summary>

A password login and a GitHub or Google login give the session different names, and Tinyauth cannot link them. A name that is not a user in `vault_tinyauth_users` is another person to the apps.

- **`service_users`** takes only names from `vault_tinyauth_users`, so list the vault name.
- **Immich and Gitea:** the second name is a new login. Link it to the same account by hand ([first sign-in](#sign-in-with-tinyauth-oidc)).
- **Renaming a user** gives it a new id in Immich and Gitea: link those accounts again.

</details>

## Session length

<details>
<summary>How long a login lasts, and logging everyone out</summary>

`tinyauth_session_expiry` is in seconds; the default is two weeks (1209600). It slides: each visit pushes it out again, so it is how long you can stay away before signing in again. Tinyauth's own default is one day. Setting `TINYAUTH_AUTH_SESSIONEXPIRY` in `tinyauth_environment` wins over it.

Sessions live in `tinyauth_data_dir`, so a redeploy keeps them. To log everyone out, stop Tinyauth, delete its database in `tinyauth_data_dir`, and start it again. Keep the `oidc` folder there: it holds the keys apps check Tinyauth's sign-ins with.

</details>
