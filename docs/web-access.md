# Web access

How to open your apps at `https://` addresses: private ones that only your own devices can reach, and public ones on the internet. Private names need the `caddy` stack, a domain on Cloudflare and the server [on your tailnet](./network.md#join-the-tailnet). Public names need the `cloudflared` stack and a domain on Cloudflare. `just settings caddy` and `just settings cloudflare` list the settings.

## How it works

```mermaid
flowchart LR
  tn["Your device, on the tailnet"] -->|"https://dozzle.pinas.example.com"| caddy[Caddy]
  inet["Any device on the internet"] -->|"https://photos.example.com"| cf[Cloudflare]
  home["A device at home"] -->|"http://192.168.1.20:2283"| own
  cf -->|tunnel| cfd[cloudflared]
  caddy --> login["Apps behind the login"]
  caddy --> own["Apps with their own login"]
  cfd --> own
```

- **Private names** lead to the server's Tailscale address, which only devices on your tailnet can reach. There, Caddy passes each request to the right app. It learns the names from the `caddy` labels in the apps' Compose files.
- **Public names** go to Cloudflare, which passes requests on through a tunnel. The `cloudflared` container opens the tunnel from the inside, so you don't open a port on your router.

## Choose how to expose an app

There are three ways to reach an app, and an app can use more than one:

| | Example | Who can reach it | What it needs |
|---|---|---|---|
| A port | `http://pinas:8080` | Your home network and your tailnet | `ports:` in the Compose file |
| A private name | `https://myapp.pinas.example.com` | Your tailnet | The `caddy` labels, and a private domain |
| A public name | `https://myapp.example.com` | Anyone on the internet | The `cloudflared` stack, and an entry in `cloudflared_ingress` |

**A private name is the best choice for most apps.** It is encrypted, works at home and away on every device that has Tailscale, and can have the login page.

**Use a port** for things that are not web pages, such as SSH or a game server, or when a device can't run Tailscale. The server has no firewall, so everyone on your home network can open a port, and what they send over plain `http://` is not encrypted.

**Use a public name** only when people without Tailscale need the app, and only for an app with a good login of its own ([how to publish it](#publish-a-public-hostname)). An app that relies on Tinyauth is only safe on the internet if you [make the login page public first](./login.md#put-the-login-in-front-of-a-public-name).

What the apps that come with the repo support:

| App | At a port | At a private name | At a public name |
|---|---|---|---|
| Immich, Gitea, ntfy | Yes | Yes | Yes |
| Copyparty | Yes | Yes, behind the login if you [choose so](../ansible/stacks/copyparty/README.md#sign-in-with-tinyauth) | Yes |
| Homebridge | Yes | No | No |
| Garage's S3 API | Yes | No | Yes |
| Every other app with a web page | No | Behind the login | Only [through Caddy and the login](./login.md#put-the-login-in-front-of-a-public-name) |

To keep an app off the home network, remove its port in its [Compose file](./apps.md#change-a-shipped-stack) and use its private name. Keep Immich's port if you use [its settings in `vars.yml`](../ansible/stacks/immich/README.md#keep-immichs-settings-in-varsyml) or the "Sign in with Tinyauth" button, because the deploy sets those through that port.

## Give the host a private domain

Every app with a `caddy` label then gets an address such as `https://dozzle.pinas.example.com`, with a certificate.

1. In `config/host_vars/pinas/vars.yml`, put `caddy` first in `stacks` and choose the domain:

   ```yaml
   stacks: [caddy, tinyauth, homepage]
   private_domain: pinas.example.com
   ```

2. In `config/group_vars/all/vars.yml`, list the domain you have at Cloudflare:

   ```yaml
   cloudflare_zones: [example.com]
   ```

3. In Cloudflare's dashboard, under My Profile → API Tokens, create two tokens with "Create Custom Token". Put them in the shared vault with `just edit vault --all`:

   | Name in the vault | Permissions | Where it is used |
   |---|---|---|
   | `vault_cloudflare_api_token` | `Zone` `DNS` `Edit` on every domain in `cloudflare_zones`, and `Account` `Cloudflare Tunnel` `Edit` for public names | On the laptop, to write DNS records |
   | `vault_caddy_dns_api_token` | `Zone` `DNS` `Edit` on the private domain's zone only | On the server, to get certificates |

   The deploy writes two DNS records at Cloudflare, `pinas.example.com` and `*.pinas.example.com`, which point at the server's Tailscale address. **It deletes any other A record of these two names.**

4. Deploy all the server's apps, because each of them has to learn its new address. The first time, the server builds Caddy, which takes 20 minutes or more on a small one:

   ```bash
   just deploy stacks --limit pinas
   ```

If you change `private_domain` later, deploy `stacks` again.

Most apps are named after their stack. Two are not: Gitea is at `git`, and the login page is at `auth`. The bare domain, `https://pinas.example.com`, shows nothing until you [choose an app for it](#add-a-name-of-your-own). On your tailnet, `http://pinas` opens the same app.

## Add a name of your own

An app gets its name from the `caddy` label in its [Compose file](./apps.md#choose-how-people-sign-in). For anything else, such as a redirect or a second address, use `caddy_sites` in the server's `vars.yml`:

```yaml
caddy_sites:
  pinas.example.com: {import: tinyauth_forwarder, reverse_proxy: "homepage:3000"}   # Homepage at the bare domain, behind the login
  gh.pinas.example.com: {redir: "https://github.com{uri}"}                          # gh.pinas.example.com/owner/repo opens GitHub
```

Each entry is an address, followed by [Caddyfile directives](https://caddyserver.com/docs/caddyfile/directives) and their arguments. `import: tinyauth_forwarder` puts the address behind the login, so the server must run `tinyauth`. After a change, deploy Caddy and Tinyauth:

```bash
just deploy caddy,tinyauth --limit pinas
```

Some apps also need to be told their new address, in their [Compose file](./apps.md#change-a-shipped-stack): Homepage in `HOMEPAGE_ALLOWED_HOSTS`, [Gitea](../ansible/stacks/gitea/README.md#settings-worth-knowing) in `GITEA__server__ROOT_URL` and ntfy in `NTFY_BASE_URL`.

Caddy can only get a certificate for names in the zone that `vault_caddy_dns_api_token` covers. Write any other name with `http://` in front.

## Publish a public hostname

Only do this for an app with its own login, because anyone on the internet can open it. To publish an app behind Tinyauth, see [login.md](./login.md#put-the-login-in-front-of-a-public-name).

1. Add `cloudflared` to the server's `stacks`, and an entry for each name:

   ```yaml
   cloudflared_ingress:
     - hostname: photos.example.com
       service: "http://immich_server:2283"   # the container's name, and the port it listens on inside
   ```

   The README of each [shipped app](../ansible/stacks/README.md) gives its `service`, and ntfy's is `http://ntfy:80`. An app of your own must be on the `stacks` network.
2. Check that `cloudflare_zones` has the domain, and that the shared vault (`just edit vault --all`) has `vault_cloudflare_account_id` and `vault_cloudflare_api_token` ([how to create the token](#give-the-host-a-private-domain)). Cloudflare's dashboard shows the account ID on the domain's Overview page.
3. Deploy. This creates the tunnel, its rules and the DNS records:

   ```bash
   just deploy cloudflared --limit pinas
   ```

If a name already has a CNAME record at Cloudflare, the deploy changes it to point at this tunnel.

To take a name down, delete its entry and deploy again. The name then answers 404. Its DNS record stays until you [delete it](#limits).

## Reach an app without Caddy or the login

When Caddy or Tinyauth is down, you can open an app through SSH:

```bash
just tunnel pinas dozzle 8080   # the server, the container, and the port from its caddy.reverse_proxy label
```

Then open `http://localhost:8080`, and press Ctrl-C when you are done. Crafty needs `https://localhost:8443`. If a container's name is not the app's name, `docker ps` on the server lists it.

## Reach an app from a device off the tailnet

Private names don't open on such a device. You have three options, the safest first:

1. **Install Tailscale on the device** and sign in. For someone else's device, first invite them to your tailnet, or share the server with them, in the Tailscale admin console. Sharing one server gives less access. Either way, their device can also reach the server's open ports, such as Gitea's or Immich's, unless you limit it in Tailscale's access rules.
2. **[Publish the app](#publish-a-public-hostname)**, if it has a login of its own. People sign in with their password in the app. A "Sign in with Tinyauth" button doesn't work for them, because they can't open the login page.
3. **[Publish it behind the login](./login.md#put-the-login-in-front-of-a-public-name)**, which makes the login page public.

## Change or replace a tunnel

The deploy finds the server's tunnel by its name, `cloudflared_tunnel_name`. If you change that name or rename the server, the deploy creates a new tunnel and moves the public names to it. Delete the old one in Cloudflare's dashboard, under Zero Trust → Networks → Tunnels.

Change the tunnel's public hostnames only in `cloudflared_ingress`. When the list changes, the deploy replaces all the rules at Cloudflare, including any option you set on them in the dashboard.

## Limits

- **Old DNS records stay.** When you change `private_domain` or remove a name from `cloudflared_ingress`, delete its records in Cloudflare's dashboard, under the domain → DNS → Records. The deploy removes them only when you [take the whole stack out](./deploy.md#switch-a-part-off).
- **There is no firewall on the server.** Every published port answers on the home network, including Caddy's 80 and 443.
- **Caddy can control Docker,** because it reads the labels through Docker's socket. Someone who breaks into Caddy controls the whole server.

## If it breaks

### A name does not open, or answers 404

First check that the device is on the tailnet. If only the names behind the login fail, see [login.md](./login.md#the-names-behind-the-login-do-not-open).

Otherwise, look at the configuration Caddy is using, on the server:

```bash
docker exec caddy cat /config/caddy/Caddyfile.autosave
```

If the name is not in it, check that the app is running and has a `caddy` label. For a new app behind the login, deploy `caddy` too, so that Caddy joins its network.

For a new app, also run `just facts myapp` on the laptop. Its network must be `login-myapp`, or `stacks` for an app with its own login. If it is `myapp_default`, the `networks:` block is missing from its Compose file.

### No zone found with name example.com

Cloudflare doesn't show this domain to your token. Check the spelling in `cloudflare_zones`, and that `vault_cloudflare_api_token` has `Zone` `DNS` `Edit` on the domain.

### The deploy fails at "Point each hostname at the tunnel"

The name already has another kind of DNS record, such as an A record, and Cloudflare doesn't allow both. Delete that record in Cloudflare's dashboard and deploy again.

### Caddy does not start: port 443 is in use

`tailscale serve` is probably using the port. On the server, run `sudo tailscale serve reset`, which removes everything it serves, and deploy `caddy` again.

<details>
<summary>Certificates, and how labels become Caddy's configuration</summary>

- Caddy gets one certificate for `*.pinas.example.com`. It proves that you own the domain by writing a DNS record, so the server does not have to be reachable from the internet. Public certificate logs show the private domain, but not the names of your apps.
- [caddy-docker-proxy](https://github.com/lucaslorentz/caddy-docker-proxy#labels-to-caddyfile-conversion) turns the labels into a Caddyfile. A dot in a label nests one directive in another, and `caddy_0` and `caddy_1` give one container two sites.

</details>
