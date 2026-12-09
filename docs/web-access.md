# Web access

How a browser request reaches an app: private `https://` names through Caddy, public hostnames through a Cloudflare Tunnel. Switch: `caddy` and `cloudflared` in the host's `stacks`. Settings: `just settings caddy`, `just settings cloudflare`. Needs: a domain on Cloudflare; for private names, the host on the tailnet ([network.md](./network.md#join-the-tailnet)).

## How it works

```mermaid
flowchart LR
  tn[Device on the tailnet] -->|"DNS: *.pinas.example.com = the host's Tailscale address"| caddy[Caddy, host ports 80 and 443]
  tn -->|"http://pinas:port"| port[An app's host port]
  lan[Device on the home network] -->|"http://LAN address:port"| port
  inet[Device on the internet] --> cf[Cloudflare] -->|tunnel| cfd[cloudflared]
  caddy -->|"asks first, for a name behind the login"| ta[Tinyauth]
  caddy --> login["Apps on tinyauth-apps and tinyauth-admin (no login of their own)"]
  caddy --> svc["Apps on stacks (their own login)"]
  cfd --> svc
```

A private name resolves, for everyone, to the host's Tailscale address, which only tailnet devices can reach. Caddy answers there and passes each name to its container. It builds that list from container labels, added to a base Caddyfile the deploy writes from your settings, and sees a container only on the three Docker networks it joins: `stacks`, `tinyauth-apps` (apps whose only login is Tinyauth, [login.md](./login.md)) and `tinyauth-admin` (Dockge alone).

The tunnel is an outbound connection from the `cloudflared` container to Cloudflare, so no router port is opened. That container joins `stacks` only: it reaches apps with their own login, and Caddy, and nothing else.

An app with a host port also opens at `http://pinas:<port>`, past Caddy and Tinyauth. Docker publishes a port on every network the host is on, and no firewall stands in front of it: the same port answers at the host's LAN address, to every device on the home network.

Tinyauth keeps a session in a cookie set for the first private domain, and a browser sends a cookie only to names under the domain it was set for. Every name behind the login is therefore under the first private domain, wherever it is reached from.

## Give the host a private domain

Apps get `https://<stack>.pinas.example.com`, with a certificate, on the tailnet only.

1. In `config/host_vars/pinas/vars.yml`, list `caddy` first in `stacks` and name the domain:

   ```yaml
   stacks: [caddy, tinyauth, homepage]
   caddy_private_domains: [pinas.example.com]
   ```

2. Put the domain's zone in `cloudflare_zones` (`config/group_vars/all/vars.yml`), and both Cloudflare tokens in the shared vault: `vault_cloudflared_api_token` and `vault_caddy_dns_api_token` (what each may do is in the details at the end of this page).
3. Deploy. It writes two DNS records per domain, `pinas.example.com` and `*.pinas.example.com`; a preview shows each one it would write as a changed item:

   ```bash
   just deploy caddy --limit pinas   # --limit: this host only
   ```

Each stack is named after its folder (`dozzle.pinas.example.com`); `gitea_subdomain`, `immich_subdomain` and `tinyauth_subdomain` change three. `http://pinas` redirects to `https://pinas.example.com`: `pinas` is the host's inventory name, so make it its MagicDNS short name. With several private domains, an app with its own login gets a name under each.

## Add a name of your own

`caddy_sites` adds sites to Caddy's base Caddyfile, as address: {Caddy directive: arguments}. It puts an app at the bare domain, or makes a redirect:

```yaml
caddy_sites:
  pinas.example.com: {import: tinyauth_forwarder, reverse_proxy: "homepage:3000"}   # the start page at the bare domain, behind the login
  gh.pinas.example.com: {redir: "https://github.com{uri}"}                          # gh.pinas.example.com/owner/repo opens GitHub
homepage_host: pinas.example.com   # Homepage answers only on its own name and this one
```

Then deploy `caddy`, with `tinyauth` when a site imports `tinyauth_forwarder` and with the app when one of its settings changed:

```bash
just deploy caddy,tinyauth --limit pinas   # caddy: the sites; tinyauth: the rule that opens a new name behind the login
```

- A value is one string, the directive's arguments as a Caddyfile has them. `{uri}` takes single braces.
- `import: tinyauth_forwarder` puts the name behind the login. It needs the `tinyauth` stack and a private domain on the host; the deploy stops without them, because Caddy would reject its whole config.
- Gitea and ntfy build their links from a base URL: change `gitea_root_url` or `ntfy_base_url` too.
- An `https` name outside the zones `vault_caddy_dns_api_token` covers gets no certificate: write it with `http://`, or add `tls: internal` (Caddy's own certificate, which browsers warn about).

## Publish a public hostname

1. Add `cloudflared` to the host's `stacks`, and one `cloudflared_ingress` entry per hostname:

   ```yaml
   cloudflared_ingress:
     - hostname: photos.example.com
       service: "http://immich_server:2283"   # container name and the port it listens on, on the stacks network
   ```

2. Check `cloudflare_zones` holds the hostname's zone, and the shared vault holds `vault_cloudflared_account_id` and `vault_cloudflared_api_token` (`Zone:DNS:Edit` on the zones and `Account:Cloudflare Tunnel:Edit`).
3. Deploy. It creates the tunnel if missing, sets its rules and points each hostname's DNS record at it (a preview shows the rules plan, and each record it would write as a changed item):

   ```bash
   just deploy cloudflared --limit pinas   # --limit: this host only
   ```

An entry has `hostname` and `service` only, no `path`. The service is `http`, because Cloudflare ends the TLS. A hostname not listed answers 404. Each app's service address is in its README ([the stack index](../ansible/stacks/README.md)).

To take a hostname down, delete its entry and deploy `cloudflared` again: the tunnel answers it 404, and its DNS record stays ([Limits](#limits)). Taking `caddy` or `cloudflared` out of `stacks` deletes the DNS records of the names still in its settings: [deploy.md](./deploy.md#switch-a-part-off).

## Choose how to expose an app

| Kind of app | Shipped stacks | Host port | Private name | Through the tunnel |
|---|---|---|---|---|
| Own login, on `stacks` | Immich, Gitea, ntfy, Copyparty without single sign-on | Yes | Under every private domain | Yes, pointed at the container |
| Own login on its port, Tinyauth on its name | Copyparty with single sign-on | Yes | Under the first private domain, behind the login | Yes, pointed at the container: the app's own login |
| Behind the login only, on `tinyauth-apps` or `tinyauth-admin` | Dozzle, Glances, Scrutiny, Homepage, Dockge, the backup viewer, the unlock page, Garage's web UI; Crafty, whose own login comes second | No | Under the first private domain, behind the login | Only [through Caddy](#reach-an-app-from-a-device-off-the-tailnet) |
| An API with its own keys | Garage's S3 API | Yes | No | Yes (`garage-cors-proxy`) |
| Host network | Homebridge | Yes | No | No |

A host port has no TLS of its own: Tailscale encrypts it on the tailnet, but on the home network it travels in plain text.

## Publish an app on a host port

A shipped stack with a host port has a `<stack>_port` setting (`just settings port`); set another number in the host's `vars.yml` to move it. To give a port to a stack that has none, or to one you made in Dockge, add `ports:` to its service, `"host:container"`, through a `compose.override.yml` in `config/stacks/<name>/` for a shipped stack:

```yaml
services:
  myapp:
    ports: ["8080:80"]   # http://pinas:8080 and http://<LAN address>:8080 reach the container's port 80
```

Deploy the stack. Publish only an app with a login of its own: a port skips Tinyauth, and an app that trusts its headers believes anyone who sends them ([login.md](./login.md)). To keep an app off the home network, give it no port and reach it through its private name.

## Reach an app from a device off the tailnet

A private name does not open on such a device: its DNS record points at a Tailscale address. Options, least exposed first:

1. **Put the device on the tailnet.** Install Tailscale on it and sign in. Nothing changes on the host.
2. **Publish the app's own login** ([above](#publish-a-public-hostname)), for an app that has one. Its "Sign in with Tinyauth" button ([login.md](./login.md#let-an-app-sign-in-through-tinyauth)) opens the login page, so off the tailnet it works only with option 3's login page published; the app's password login works either way.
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
   just deploy caddy,tinyauth,cloudflared --limit pinas   # Caddy gets the two sites, Tinyauth the new name's rule, Cloudflare the two hostnames
   ```

   The two hostnames' own DNS records win over the wildcard, so tailnet devices reach them through Cloudflare too. A `caddy_sites` address is an app of its own: if `app_users` limits Dockge, list the address there too ([login.md](./login.md#decide-who-may-open-an-app)). This puts the login page on the internet: give every user a `totp` secret first ([login.md](./login.md#add-two-factor-codes)).

## Change or replace a tunnel

The deploy finds the host's tunnel by name, `cloudflared_tunnel_name`. After a name change (the host's inventory name, or the setting), it creates a tunnel under the new name and points the hostnames at it. The old tunnel stays in the Cloudflare dashboard (Zero Trust, Networks, Tunnels) until you delete it there. A locally managed tunnel of that name stops the deploy: migrate it in the dashboard, or delete it.

## Limits

- A hostname belongs to one host's `cloudflared_ingress`; the deploy stops otherwise.
- While a stack stays in `stacks`, a deploy writes its DNS records and deletes none. The records of a domain taken out of `caddy_private_domains`, or of a hostname taken out of `cloudflared_ingress`, stay in Cloudflare: the first points at a tailnet address, the second at the tunnel, which answers 404. Delete them in the Cloudflare dashboard (the domain, DNS, Records).
- A DNS record is written by name, whoever made the one there. A CNAME on a `cloudflared_ingress` hostname is pointed at this host's tunnel, also one that a tunnel outside this repo serves. On a private domain and its wildcard, every other A record is deleted.
- No firewall stands in front of the host: every published port, Caddy's 80 and 443 included, answers on the home network as well as the tailnet. A private name resolves only to the Tailscale address, so a LAN device reaches Caddy's sites only when it asks for the name at the LAN address on purpose; a host port it reaches directly.
- Caddy reads the labels through the Docker socket, so whoever takes over Caddy controls every container and the host. Dockge and the Gitea runner hold it too.
- Caddy's image is built on the host. The first build compiles Caddy: 20 minutes or more on a small host.

## If it breaks

### A name does not open, or answers 404

Caddy has no site for it. Read the config Caddy built, on the host:

```bash
docker exec caddy cat /config/caddy/Caddyfile.autosave   # every site: the base Caddyfile plus the labels
```

A missing site means the container is not running, has no `caddy` label, or is on none of Caddy's three networks. If the names behind the login fail and the others open, see [login.md](./login.md#the-names-behind-the-login-do-not-open).

### No zone found with name example.com

The deploy asks Cloudflare for the zone by the domain's name in `cloudflare_zones`. Check the name's spelling there, and that `vault_cloudflared_api_token` has `Zone:DNS:Edit` on that zone.

### The deploy fails at "Point each hostname at the tunnel"

The hostname holds a record that is not a CNAME (an A record, say), and Cloudflare refuses a CNAME beside it. Delete that record in the Cloudflare dashboard and deploy again.

### Caddy does not start: port 443 is in use

`tailscale serve` holds the port, and Tailscale keeps that across reboots. Run `sudo tailscale serve reset` on the host and deploy `caddy` again.

<details>
<summary>DNS records, certificates, the two tokens and label syntax</summary>

- **Certificates:** one wildcard certificate per private domain, through the DNS challenge (a DNS record proves you own the domain, so no port is opened). Public certificate logs show only `*.pinas.example.com`.
- **DNS records:** written by [community.general.cloudflare_dns](https://docs.ansible.com/ansible/latest/collections/community/general/cloudflare_dns_module.html). Each carries a comment that starts `managed by simple-nas`, so you can tell them apart in the dashboard; the deploy does not read it.
- **Tunnel:** its rules live at Cloudflare; the host holds only the tunnel's own token.
- **Two tokens:** every Cloudflare API call runs on your laptop with `vault_cloudflared_api_token`, which never reaches a host. `vault_caddy_dns_api_token` is on the host, in Caddy's `.env`, for the DNS challenge. Give it only `Zone:DNS:Edit` on the private domain's zone, so a stolen host cannot edit other zones or tunnels.
- **Labels:** Caddy's config comes from [caddy-docker-proxy](https://github.com/lucaslorentz/caddy-docker-proxy#labels-to-caddyfile-conversion): dots nest directives, and `caddy_0`, `caddy_1` give one container several sites. The sites that follow settings (the 404 for an unknown name, the login snippet, `caddy_sites`) are in `/opt/stacks/caddy/base/Caddyfile`, rendered from `ansible/stacks/caddy/Caddyfile.j2`; Caddy reads a changed one within 30 seconds, with no restart.

</details>
