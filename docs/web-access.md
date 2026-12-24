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
  caddy --> login["Apps behind the login, each on its own network with Caddy"]
  caddy --> svc["Apps on stacks (their own login)"]
  cfd --> svc
```

A private name resolves, for everyone, to the host's Tailscale address, which only tailnet devices can reach. Caddy answers there and passes each name to its container. It builds that list from container labels, added to a base Caddyfile the deploy writes from your settings, and sees a container only on a Docker network it joins: `stacks`, shared by the apps with their own login, one `login-<stack>` network per app whose only login is Tinyauth, shared with Caddy alone ([login.md](./login.md#how-it-works)), and on a host with Tinyauth `tinyauth-apps`, for apps you run by hand or in Dockge.

The tunnel is an outbound connection from the `cloudflared` container to Cloudflare, so no router port is opened. That container joins `stacks` only: it reaches apps with their own login, and Caddy, and nothing else.

An app with a host port also opens at `http://pinas:<port>`, past Caddy and Tinyauth. Docker publishes a port on every network the host is on, and no firewall stands in front of it: the same port answers at the host's LAN address, to every device on the home network.

## Give the host a private domain

Apps get `https://<stack>.pinas.example.com`, with a certificate, on the tailnet only.

1. In `config/host_vars/pinas/vars.yml`, list `caddy` first in `stacks` and name the domain:

   ```yaml
   stacks: [caddy, tinyauth, homepage]
   private_domain: pinas.example.com
   ```

2. Put the domain's zone in `cloudflare_zones` (`config/group_vars/all/vars.yml`).
3. In Cloudflare's dashboard, under My Profile → API Tokens, create two tokens with "Create Custom Token", and put them in the shared vault (`just edit vault --all`):
   - `vault_cloudflare_api_token`: `Zone` `DNS` `Edit` on every zone in `cloudflare_zones`, and `Account` `Cloudflare Tunnel` `Edit` if you publish public hostnames. It stays on the laptop.
   - `vault_caddy_dns_api_token`: `Zone` `DNS` `Edit` on the private domain's zone only. It goes to the host, for Caddy's certificates.
4. Deploy. It writes two DNS records, `pinas.example.com` and `*.pinas.example.com`; a preview shows each one it would write as a changed item:

   ```bash
   just deploy caddy --limit pinas   # --limit: this host only
   ```

Each name is the `caddy:` label in the app's `compose.yml`: `dozzle.${DOMAIN}` is `dozzle.pinas.example.com`. Most are named after the stack; Gitea is `git`, and the login page is `auth` ([login.md](./login.md#put-the-login-in-front-of-a-public-name)). `http://pinas` redirects to `https://pinas.example.com`: `pinas` is the host's inventory name, so make it its MagicDNS short name.

## Add a name of your own

`caddy_sites` adds sites to Caddy's base Caddyfile, as address: {Caddy directive: arguments}. It puts an app at the bare domain, or makes a redirect:

```yaml
caddy_sites:
  pinas.example.com: {import: tinyauth_forwarder, reverse_proxy: "homepage:3000"}   # the start page at the bare domain, behind the login
  gh.pinas.example.com: {redir: "https://github.com{uri}"}                          # gh.pinas.example.com/owner/repo opens GitHub
```

Then deploy `caddy`, with `tinyauth` when a site imports `tinyauth_forwarder` and with the app when one of its settings changed:

```bash
just deploy caddy,tinyauth --limit pinas   # caddy: the sites; tinyauth: the rule that opens a new name behind the login
```

- A value is one string, the directive's arguments as a Caddyfile has them. `{uri}` takes single braces.
- `import: tinyauth_forwarder` puts the name behind the login. It needs the `tinyauth` stack and a private domain on the host; the deploy stops without them, because Caddy would reject its whole config.
- Homepage answers only on the addresses in `HOMEPAGE_ALLOWED_HOSTS`, and Gitea and ntfy build their links from `GITEA__server__ROOT_URL` and `NTFY_BASE_URL`: change that line in the app's `compose.yml` too ([how](./extending.md#change-a-shipped-stack)).
- An `https` name outside the zones `vault_caddy_dns_api_token` covers gets no certificate: write it with `http://`, or add `tls: internal` (Caddy's own certificate, which browsers warn about).

## Publish a public hostname

1. Add `cloudflared` to the host's `stacks`, and one `cloudflared_ingress` entry per hostname:

   ```yaml
   cloudflared_ingress:
     - hostname: photos.example.com
       service: "http://immich_server:2283"   # container name and the port it listens on, on the stacks network
   ```

2. Check `cloudflare_zones` holds the hostname's zone, and the shared vault holds `vault_cloudflare_account_id` and `vault_cloudflare_api_token` (`Zone:DNS:Edit` on the zones and `Account:Cloudflare Tunnel:Edit`).
3. Deploy. It creates the tunnel if missing, sets its rules and points each hostname's DNS record at it (a preview shows the rules plan, and each record it would write as a changed item):

   ```bash
   just deploy cloudflared --limit pinas   # --limit: this host only
   ```

An entry has `hostname` and `service` only, no `path`. The service is `http`, because Cloudflare ends the TLS. A hostname not listed answers 404. Each app's service address is in its README ([the stack index](../ansible/stacks/README.md)).

To take a hostname down, delete its entry and deploy `cloudflared` again: the tunnel answers it 404, and its DNS record stays ([Limits](#limits)). Taking `caddy` or `cloudflared` out of `stacks` deletes the DNS records of the names still in its settings: [deploy.md](./deploy.md#switch-a-part-off).

## Choose how to expose an app

| Kind of app | Shipped stacks | Host port | Private name | Through the tunnel |
|---|---|---|---|---|
| Own login, on `stacks` | Immich, Gitea, ntfy, Copyparty without single sign-on | Yes | Yes | Yes, pointed at the container |
| Own login on its port, Tinyauth on its name | Copyparty with single sign-on | Yes | Behind the login | Yes, pointed at the container: the app's own login |
| Behind the login only, on its own `login-<stack>` network | Dozzle, Glances, Scrutiny, Homepage, Dockge, the backups page, the unlock page, Garage's web UI; Crafty, whose own login comes second | No | Behind the login | Only [through Caddy](#reach-an-app-from-a-device-off-the-tailnet) |
| An API with its own keys | Garage's S3 API | Yes | No | Yes (`garage-cors-proxy`) |
| Host network | Homebridge | Yes | No | No |

A host port has no TLS of its own: Tailscale encrypts it on the tailnet, but on the home network it travels in plain text.

## Publish an app on a host port

A port is a line in the app's `compose.yml`, `"host:container"`. This one moves Gitea's web page to 3300:

```yaml
# ansible/stacks/gitea/compose.yml
    ports:
      - "2222:22"     # SSH clones
      - "3300:3000"   # the web page: http://pinas:3300, and the same port on the host's LAN address
```

Deploy the stack. To move it on one host only, or to give a stack made in Dockge a port, the same line goes in another file: [extending.md](./extending.md#change-a-shipped-stack). Publish only an app with a login of its own, or one you mean to leave open: a port skips Tinyauth ([why that matters](./login.md#how-it-works)), so the deploy stops for one on an app behind the login unless [`x-open-ports`](./extending.md#choose-how-people-sign-in) allows it. To keep an app off the home network, give it no port and reach it through its private name.

## Reach an app without Caddy or the login

When Caddy or Tinyauth is down, or to look at an app past them, open a tunnel over SSH from the laptop:

```bash
just tunnel pinas dozzle 8080   # the host, the container, and the port in its caddy.reverse_proxy label
```

Then open `http://localhost:8080`; Ctrl-C closes it. It needs only SSH and a running container, no published port. The container is the `container_name` in the app's Compose file; one without it has a name Compose made, which `docker ps` on the host lists. Without `just`, the same two steps:

```bash
ssh pi@pinas "docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' dozzle"   # the container's address, say 172.20.0.2
ssh -N -L 8080:172.20.0.2:8080 pi@pinas   # -N: no shell; -L: port 8080 here goes to that address and port from the host
```

What each app shows without the login: Dozzle, Glances, Scrutiny, Dockge, Garage's page and the backups page open as they are; Crafty asks for its own login, over `https://`; Homepage refuses the address. On the host itself, `docker logs <container>` and `docker compose` in `/opt/stacks/<app>` always work.

## Reach an app from a device off the tailnet

A private name does not open on such a device: its DNS record points at a Tailscale address. Options, least exposed first:

1. **Put the device on the tailnet.** Install Tailscale on it and sign in. Nothing changes on the host.
2. **Publish the app's own login** ([above](#publish-a-public-hostname)), for an app that has one. Its "Sign in with Tinyauth" button ([login.md](./login.md#let-an-app-sign-in-through-tinyauth)) opens the login page, so off the tailnet it works only with option 3's login page published; the app's password login works either way.
3. **Publish a name behind the login**: the tunnel hands it to Caddy, which asks Tinyauth first. On a free Cloudflare plan the name is one level under the zone, and the login page then moves there too: [login.md](./login.md#put-the-login-in-front-of-a-public-name).

## Change or replace a tunnel

The deploy finds the host's tunnel by name, `cloudflared_tunnel_name`. After a name change (the host's inventory name, or the setting), it creates a tunnel under the new name and points the hostnames at it. The old tunnel stays in the Cloudflare dashboard (Zero Trust, Networks, Tunnels) until you delete it there. A locally managed tunnel of that name stops the deploy: migrate it in the dashboard, or delete it.

## Limits

- A hostname belongs to one host's `cloudflared_ingress`; the deploy stops otherwise.
- While a stack stays in `stacks`, a deploy writes its DNS records and deletes none. The records of an earlier `private_domain`, or of a hostname taken out of `cloudflared_ingress`, stay in Cloudflare: the first points at a tailnet address, the second at the tunnel, which answers 404. Delete them in the Cloudflare dashboard (the domain, DNS, Records).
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

A missing site means the container is not running, has no `caddy` label, or is on no network Caddy joins: a new stack behind the login needs a deploy of `caddy` with it. If the names behind the login fail and the others open, see [login.md](./login.md#the-names-behind-the-login-do-not-open).

### No zone found with name example.com

The deploy asks Cloudflare for the zone by the domain's name in `cloudflare_zones`. Check the name's spelling there, and that `vault_cloudflare_api_token` has `Zone:DNS:Edit` on that zone.

### The deploy fails at "Point each hostname at the tunnel"

The hostname holds a record that is not a CNAME (an A record, say), and Cloudflare refuses a CNAME beside it. Delete that record in the Cloudflare dashboard and deploy again.

### Caddy does not start: port 443 is in use

`tailscale serve` holds the port, and Tailscale keeps that across reboots. Run `sudo tailscale serve reset` on the host and deploy `caddy` again.

<details>
<summary>DNS records, certificates, the two tokens and label syntax</summary>

- **Certificates:** one wildcard certificate for the private domain, through the DNS challenge (a DNS record proves you own the domain, so no port is opened). Public certificate logs show only `*.pinas.example.com`.
- **DNS records:** written by [community.general.cloudflare_dns](https://docs.ansible.com/ansible/latest/collections/community/general/cloudflare_dns_module.html). Each carries a comment that starts `managed by simple-nas`, so you can tell them apart in the dashboard; the deploy does not read it.
- **Tunnel:** its rules live at Cloudflare; the host holds only the tunnel's own token.
- **Two tokens:** every Cloudflare API call runs on your laptop with `vault_cloudflare_api_token`, which never reaches a host. `vault_caddy_dns_api_token` is on the host, in Caddy's `.env`, for the DNS challenge; its narrow permission is why a stolen host cannot edit other zones or tunnels.
- **Labels:** Caddy's config comes from [caddy-docker-proxy](https://github.com/lucaslorentz/caddy-docker-proxy#labels-to-caddyfile-conversion): dots nest directives, and `caddy_0`, `caddy_1` give one container several sites. The sites that follow settings (the 404 for an unknown name, the login snippet, `caddy_sites`) are in `/opt/stacks/caddy/base/Caddyfile`, rendered from `ansible/stacks/caddy/Caddyfile.j2`; Caddy reads a changed one within 30 seconds, with no restart.

</details>
