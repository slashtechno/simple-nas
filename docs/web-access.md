# Web access

How a browser request reaches an app: private `https://` names through Caddy, public hostnames through a Cloudflare Tunnel. Switches: `caddy` and `cloudflared` in the host's `stacks`. Settings: `just settings caddy`, `just settings cloudflare`. Needs: a domain on Cloudflare; for private names, the host on the tailnet ([network.md](./network.md#join-the-tailnet)).

## How it works

```mermaid
flowchart LR
  tn[Device on the tailnet] -->|"DNS: *.pinas.example.com = the host's Tailscale address"| caddy[Caddy, host ports 80 and 443]
  tn -->|"http://pinas:port"| port[An app's host port]
  inet[Device on the internet] --> cf[Cloudflare] -->|tunnel| cfd[cloudflared]
  caddy -->|"asks first, for a name behind the login"| ta[Tinyauth]
  caddy --> login["Apps on tinyauth-apps and tinyauth-admin (no login of their own)"]
  caddy --> svc["Apps on services (their own login)"]
  cfd --> svc
```

A private name resolves, for everyone, to the host's Tailscale address, which only tailnet devices can reach. Caddy answers there and passes each name to its container. It builds that list from container labels, and sees a container only on the three Docker networks it joins: `services`, `tinyauth-apps` (apps whose only login is Tinyauth, [login.md](./login.md)) and `tinyauth-admin` (Dockge alone).

The tunnel is an outbound connection from the `cloudflared` container to Cloudflare, so no router port is opened. That container joins `services` only: it reaches apps with their own login, and Caddy, and nothing else.

An app with a host port also opens at `http://pinas:<port>` on the tailnet, past Caddy and Tinyauth.

## Give the host a private domain

Apps get `https://<stack>.pinas.example.com`, with a Let's Encrypt certificate, on the tailnet only.

1. In `config/host_vars/pinas/vars.yml`, list `caddy` first in `stacks` and name the domain:

   ```yaml
   stacks: [caddy, tinyauth, homepage]
   caddy_private_domains: [pinas.example.com]
   ```

2. Put the domain's zone in `cloudflare_zones` (`config/group_vars/all/vars.yml`), and both Cloudflare tokens in the shared vault: `vault_cloudflared_api_token` and `vault_caddy_dns_api_token` (what each may do is in the details at the end of this page).
3. Deploy. The DNS plan (create, update, delete) prints first, also in a preview:

   ```bash
   just deploy caddy --limit pinas   # --limit: this host only
   ```

Each stack is named after its folder (`dozzle.pinas.example.com`); `gitea_subdomain`, `immich_subdomain` and `tinyauth_subdomain` change three. A name no app has answers 404. `http://pinas` redirects to `https://pinas.example.com`: `pinas` is the host's inventory name, so make it its MagicDNS short name.

With several private domains, an app with its own login gets a name under each. An app behind the login gets a name under the first only ([why](#reach-an-app-from-a-device-off-the-tailnet)).

An app of your own takes a name with three labels: [extending.md](./extending.md).

## Add a name of your own

`caddy_sites` adds sites to Caddy, as address: {Caddy directive: arguments}. It puts an app at the bare domain, or makes a redirect:

```yaml
caddy_sites:
  pinas.example.com: {import: tinyauth_forwarder, reverse_proxy: "homepage:3000"}   # the start page at the bare domain, behind the login
  gh.pinas.example.com: {redir: "https://github.com{uri}"}                          # gh.pinas.example.com/owner/repo opens GitHub
homepage_host: pinas.example.com   # Homepage answers only on its own name and this one
```

Then `just deploy caddy --limit pinas` (and the app, when one of its settings changed).

- A name under a private domain gets a certificate. `reverse_proxy` takes `container:port`.
- A value is one string. `{uri}` takes single braces; write `$` as `$$`.
- `import: tinyauth_forwarder` puts the name behind the login. It needs the `tinyauth` stack and a private domain on the host; the deploy stops without them, because Caddy would reject its whole config.
- Gitea and ntfy build their links from a base URL: change `gitea_root_url` or `ntfy_base_url` too.

## Publish a public hostname

1. Add `cloudflared` to the host's `stacks`, and one `cloudflared_ingress` entry per hostname:

   ```yaml
   cloudflared_ingress:
     - hostname: photos.example.com
       service: "http://immich_server:2283"   # container name and the port it listens on, on the services network
   ```

2. Check `cloudflare_zones` holds the hostname's zone, and the shared vault holds `vault_cloudflared_account_id` and `vault_cloudflared_api_token` (`Zone:DNS:Edit` on the zones and `Account:Cloudflare Tunnel:Edit`).
3. Deploy. It creates the tunnel if missing, sets its rules and its DNS records (the plan prints first, also in a preview):

   ```bash
   just deploy cloudflared --limit pinas   # --limit: this host only
   ```

An entry has `hostname` and `service` only, no `path`. The service is `http`, because Cloudflare ends the TLS. A hostname not listed answers 404. Each app's service address is in its README ([the stack index](../ansible/stacks/README.md)); Immich and Gitea also need the public name in `immich_extra_origins` or `gitea_root_url`.

To take a hostname down, delete its entry and deploy `cloudflared` again.

## Choose how to expose an app

| Kind of app | Shipped stacks | Host port | Private name | Through the tunnel |
|---|---|---|---|---|
| Own login, on `services` | Immich, Gitea, ntfy, Copyparty without single sign-on | Yes | Under every private domain | Yes, pointed at the container |
| Own login on its port, Tinyauth on its name | Crafty, Copyparty with single sign-on | Yes | Under the first private domain, behind the login | Yes, pointed at the container: the app's own login |
| No login of its own, on `tinyauth-apps` or `tinyauth-admin` | Dozzle, Scrutiny, Homepage, Dockge, the backup viewer, the unlock page, Garage's web UI | No | Under the first private domain, behind the login | Only [through Caddy](#reach-an-app-from-a-device-off-the-tailnet) |
| An API with its own keys | Garage's S3 API | Yes | No | Yes (`garage-cors-proxy`) |
| Host network | Homebridge | Yes | No | No |

A host port has no TLS of its own; the tailnet already encrypts it.

## Reach an app from a device off the tailnet

A private name does not open on such a device: its DNS record points at a Tailscale address.

Tinyauth keeps a session in a cookie set for the first private domain (`pinas.example.com`), and a browser sends a cookie only to names under the domain it was set for. A protected app at another domain would never see the session, so a sign-in there would never stick. Every name behind the login is therefore under the first private domain, and publishing one means publishing it under that domain, login page included.

An app that signs in with OpenID Connect (Immich or Gitea on a public hostname, [login.md](./login.md#let-an-app-sign-in-through-tinyauth)) is not bound by this: it keeps its own session cookie on its own domain and uses Tinyauth only during sign-in. That step opens the login page, so off the tailnet it works only when the login page is published too. The app's password login works either way.

Options, least exposed first:

1. **Put the device on the tailnet.** Install Tailscale on it and sign in. Nothing changes on the host.
2. **Publish the app's own login** ([above](#publish-a-public-hostname)), for an app that has one.
3. **Publish a protected name through Caddy**, under the first private domain, with the login page:

   ```yaml
   stacks: [caddy, tinyauth, cloudflared, dockge]
   cloudflared_ingress:                                    # the tunnel hands both names to Caddy
     - {hostname: dockge.pinas.example.com, service: "http://caddy:80"}
     - {hostname: auth.pinas.example.com, service: "http://caddy:80"}
   caddy_sites:                                            # http:// sites, because Cloudflare ends the TLS
     http://dockge.pinas.example.com: {import: tinyauth_forwarder, reverse_proxy: "dockge:5001"}
     http://auth.pinas.example.com: {reverse_proxy: "tinyauth:3000"}
   ```

   ```bash
   just deploy caddy,cloudflared --limit pinas   # Caddy gets the two sites, Cloudflare the two hostnames
   ```

   The two hostnames' own DNS records win over the wildcard, so tailnet devices reach them through Cloudflare too. This puts the login page on the internet: give every user a `totp` secret first ([login.md](./login.md#add-two-factor-codes)).

## Change or replace a tunnel

The deploy finds the host's tunnel by name, `cloudflared_tunnel_name`. Set it to keep a tunnel that has another name.

After a name change (the host's inventory name, or the setting), the deploy creates a tunnel under the new name, then stops because the DNS records still point at the old one. Delete the old tunnel in the Cloudflare dashboard (Zero Trust, Networks, Tunnels) and deploy again: the records move and the host gets the new token. The public hostnames are down in between.

A locally managed tunnel with that name (its rules in a file on a host) also stops the deploy. Use the tunnel's migrate option in the dashboard, or delete it, and deploy again.

## Remove Caddy or the tunnel

Take the stack out of `stacks` and deploy ([deploy.md](./deploy.md)). Before the stack stops, its `remove.yml` deletes its DNS records at Cloudflare and, for the tunnel, empties its rules. The empty tunnel stays in the dashboard until you delete it there.

## Limits

- A hostname belongs to one host's `cloudflared_ingress`; the deploy stops otherwise.
- Caddy's image is built on the host. The first build compiles Caddy: 20 minutes or more on a small host.

## If it breaks

### A name does not open, or answers 404

Caddy has no site for it. Read the config Caddy built, on the host:

```bash
docker exec caddy cat /config/caddy/Caddyfile.autosave   # every site, as Caddy reads the labels
```

A missing site means the container is not running, has no `caddy` label, or is on none of Caddy's three networks. If the names behind the login fail and the others open, see [login.md](./login.md#the-names-behind-the-login-do-not-open).

### Caddy does not start: port 443 is in use

`tailscale serve` holds the port, and Tailscale keeps that across reboots. Run `sudo tailscale serve reset` on the host and deploy `caddy` again.

<details>
<summary>DNS records, certificates, the two tokens and label syntax</summary>

- **Private names:** per private domain, two DNS-only A records (`pinas.example.com` and `*.pinas.example.com`) point at the host's Tailscale address. Each carries the comment `managed by simple-nas, caddy <host>`; a record with that comment whose domain left `caddy_private_domains` is deleted.
- **Certificates:** one wildcard certificate per private domain, through the DNS challenge (a DNS record proves you own the domain, so no port is opened). Public certificate logs show only `*.pinas.example.com`. Losing `caddy_data_dir` means the certificates are issued again.
- **Two tokens:** every Cloudflare API call runs on your laptop with `vault_cloudflared_api_token`, which never reaches a host. `vault_caddy_dns_api_token` is on the host, in Caddy's `.env`, for the DNS challenge. Give it only `Zone:DNS:Edit` on the private domain's zone, so a stolen host cannot edit other zones or tunnels.
- **Labels:** Caddy's config comes from [caddy-docker-proxy](https://github.com/lucaslorentz/caddy-docker-proxy#labels-to-caddyfile-conversion): dots nest directives, and `caddy_0`, `caddy_1` give one container several sites. The image's versions are build arguments in `ansible/stacks/caddy/compose.yml.j2`.
- **The tunnel** is remotely managed: its rules live at Cloudflare. The host holds only the tunnel token, fetched on each deploy.
- **Public hostnames:** each gets a proxied CNAME to `<tunnel id>.cfargotunnel.com` with the comment `managed by simple-nas, tunnel <tunnel name>`. A listed hostname's record is kept, or pointed at this tunnel, when it has the comment, points here already, or points at a deleted tunnel. A record not listed is deleted when it has the comment or points at this tunnel (also a hostname added in the Zero Trust dashboard); one that points at a deleted tunnel without the comment is only named in the plan.
- **Foreign records:** a name whose record is another type, lacks the comment (private names), points at another tunnel that exists, or has a second record beside it stops the deploy. Delete the record in the Cloudflare dashboard (DNS) if it is unused.

</details>

