# Apps

How to add or change an app. If an app needs steps that Compose can't do, see [changing-the-code.md](./changing-the-code.md#the-files-a-stack-can-hold).

An app is a folder with a `compose.yml` in it, also called a stack. Yours go in `config/stacks/<name>/`, and the ones that come with the repo are in `ansible/stacks/<name>/` ([list](../ansible/stacks/README.md)). A server runs the apps named in its `stacks` setting. The deploy copies each folder to `/opt/stacks/<name>` on the server.

## Add a stack

This example is an app without a login of its own, which you put behind the server's login page. Its documentation gives this:

```yaml
services:
  myapp:
    image: example/myapp:latest
    ports:
      - "8080:80"
    volumes:
      - ./data:/data
    environment:
      API_KEY: changeme
```

Save it as `config/stacks/myapp/compose.yml`, and change it to this. The folder's name can have lower-case letters, digits and `-`.

```yaml
services:
  myapp:
    image: example/myapp:1.2.3             # a fixed version, so that it only updates when you say so
    container_name: myapp
    restart: unless-stopped
    volumes:
      - ${FAST}/appdata/myapp:/data        # on the data drive, where the backup finds it
    environment:
      API_KEY: ${MYAPP_API_KEY}            # from the vault: vault_myapp_api_key, which you add in step 1 below
    labels:
      caddy: myapp.${DOMAIN}               # its address: https://myapp.pinas.example.com
      caddy.import: tinyauth_forwarder     # ask for the login first
      caddy.reverse_proxy: myapp:80        # the service above, and the port it listens on inside the container
      homepage.name: My App                # optional: a tile on Homepage
      homepage.href: https://myapp.${DOMAIN}

networks:
  default:
    name: login-${COMPOSE_PROJECT_NAME}    # copy these three lines as they are
    external: true
```

Then:

1. Put the secret in the vault with `just edit vault --host pinas`. The Compose file above uses it as `${MYAPP_API_KEY}`, so in the vault it is called `vault_myapp_api_key`: `vault_`, and then the same name in small letters.

   ```yaml
   vault_myapp_api_key: "abc123"   # the key you got from the service, or a password you make up (openssl rand -hex 32)
   ```

2. Add `myapp` to the `stacks` list in `config/host_vars/pinas/vars.yml`. This app uses the login page, so `caddy` and `tinyauth` must be in the list too, and the server needs a [private domain](./web-access.md#give-the-host-a-private-domain). If you use `homepage`, keep it last.

   ```yaml
   stacks: [caddy, tinyauth, dozzle, myapp, homepage]
   ```

3. Check, preview and deploy. Caddy, Tinyauth and Homepage have to learn about the new app, so deploy them too:

   ```bash
   just check-config
   just preview myapp --limit pinas
   just deploy caddy,tinyauth,myapp,homepage --limit pinas   # leave out homepage if you don't run it
   ```

After that, `just deploy myapp --limit pinas` is enough, unless you change the address, who may open the app, or the tile. `config.example/stacks/example` is a small app like this one that really runs.

**If the app has its own login,** it can be simpler, because it needs neither Caddy nor Tinyauth:

```yaml
services:
  myapp:
    image: example/myapp:1.2.3
    container_name: myapp
    restart: unless-stopped
    ports:
      - "8080:80"                          # http://pinas:8080
    volumes:
      - ${FAST}/appdata/myapp:/data
```

Deploy only `myapp`. Anyone on your home network can then open it. To give it an `https://` address too, see [The app's own login](#3-the-apps-own-login).

Other things you may find in an app's example:

| The app's example has | What to do |
|---|---|
| `./data:/data`, or a named volume that holds data | Use `${FAST}/appdata/myapp:/data`, or `${PRIMARY}/appdata/myapp:/data` for large files. |
| `ports:` | Keep it if the app has its own login. Remove it if the app goes [behind the login](#choose-how-people-sign-in). |
| A `.env` file, or `env_file: .env` | Move each variable to `environment:`, and the secrets to the vault. |
| `network_mode: host` | Keep it, and leave out the `networks:` block. |
| Another file, named under `extends:` or `include:` | Put it beside `compose.yml`. Its name can't start with `compose.`. |
| A database | Add a script that [dumps it for the backup](./backups.md#dump-a-database). |
| A key that the app only shows you after its first start | See if an environment variable can set it. If not, deploy once, then put the key in the vault. |

## Change a shipped stack

Port, version, memory limit, data folder, address and environment variables are all in the app's `compose.yml`. You can edit that file, or write only your changes in a second file, which stays separate when you pull a newer version of this repo:

| File | Applies to |
|---|---|
| `config/stacks/<name>/compose.override.yml` | Every server |
| `config/stacks/<name>/compose.<host>.yml` | One server, such as `compose.pinas.yml`. If both files set the same thing, this one is used. |

```yaml
# config/stacks/gitea/compose.pinas.yml
services:
  gitea:
    environment:
      GITEA__log__LEVEL: Debug                  # added, or replaces the one of the same name
    ports: !override ["2222:22", "3300:3000"]   # replaces the whole list
```

A variable or label in your file replaces the one with the same name. A volume replaces the one that is mounted at the same path in the container. Ports are different: yours are added to the old ones, unless you write `!override` ([Compose's rules](https://docs.docker.com/reference/compose-file/merge/)). To see the result, run `docker compose config` in the app's folder on the server. It prints secrets too.

To undo a change, delete the lines and deploy again. Some apps save the value and keep using it, such as [Gitea](../ansible/stacks/gitea/README.md#change-any-gitea-option).

A few options are settings instead, because the deploy has to do something with them. `just settings <name>` lists them.

## What a Compose file can use

Values of your own go in `vars.yml`, or in the vault if they are secret. Start the name with the app's name, and write it in capitals in the Compose file:

| You write | The Compose file uses |
|---|---|
| `myapp_port: 8080` in `vars.yml` | `${MYAPP_PORT}` |
| `vault_myapp_password: "..."` in the vault | `${MYAPP_PASSWORD}` |

Only `myapp` can use them; [a value for several apps](#share-a-value-between-apps) starts with `shared_`. If the app's name has a `-`, write `_` in its place: `my-app` uses `my_app_port`. A value that is the same on every server can stand in the Compose file itself.

The deploy fills in these names for you:

| Name | What it is | Where it comes from |
|---|---|---|
| `${DOMAIN}` | The server's private domain, such as `pinas.example.com` | `private_domain` (`localhost` if the server has none, or doesn't run `caddy`) |
| `${FAST}` | Where the drive for small, busy data is mounted | The entry in `drives` with the role `fast` |
| `${PRIMARY}` | Where the drive for large files is mounted | The entry in `drives` with the role `primary` |
| `${HOST}` | The server's short name, such as `pinas` | `config/inventory.yml` |
| `${ADDRESS}` | The address Ansible uses to reach the server | `ansible_host` in `config/inventory.yml` |
| `${TZ}` | The time zone | `timezone` |
| `${COMPOSE_PROJECT_NAME}` | The app's name, which is its folder's name | Compose itself |
| `${MYAPP_ALERT_URL}`, `${MYAPP_ALERT_USER}`, `${MYAPP_ALERT_PASSWORD}`, `${MYAPP_ALERT_SHOUTRRR}` | Where the app sends its [alerts](./alerts.md#send-alerts-from-an-app-of-your-own) | `myapp_alert_to` |
| `${FILES_CHECKSUM}` | A value that changes when a file beside `compose.yml` changes, used to recreate the container | Calculated by the deploy ([example](#give-it-a-config-file)) |

The app can also use a value that is already somewhere else, such as a password from `vault_users`. Add an entry that refers to it. If the value is secret, start the entry's name with `vault_`, as for any other secret:

```yaml
vault_myapp_files_password: "{{ vault_users.myapp.password }}"   # becomes ${MYAPP_FILES_PASSWORD}
```

Don't write a secret in `compose.yml` itself: that file is in git, and `just preview` prints its changes. For a real dollar sign in a Compose file, write `$$`. In the vault and in `vars.yml`, write it as it is.

`just facts myapp` lists the names an app gets, under `env_names`.

### Share a value between apps

Start the name with `shared_` instead of an app's name, and every app's Compose file can use it:

```yaml
# config/host_vars/pinas/vars.yml, or config/group_vars/all/vars.yml for every server
shared_login_host: auth-pinas.example.com   # becomes ${SHARED_LOGIN_HOST}
```

If both files set it, the server's own value is used. A secret goes in the vault as `vault_shared_<what>`. After you change the value, deploy every app that uses it.

### Follow a secret into a container

When an app says that its password is wrong, compare the value in these four places:

| Where | What it looks like |
|---|---|
| The vault on your laptop | `vault_myapp_api_key: "abc123"` |
| `/opt/stacks/myapp/.env` on the server, which the deploy writes | `MYAPP_API_KEY=abc123` |
| `compose.yml`, where Compose fills in the value | `API_KEY: ${MYAPP_API_KEY}` |
| Inside the container | `API_KEY=abc123` |

If the value in `.env` is wrong, look in the vault, and check that you deployed after the change. If it is right there, the cause is in `compose.yml` or in the app. Many apps read a password only the first time they start and keep it in their database after that. A new value in the vault then changes nothing, and you have to change the password in the app as well.

## Choose how people sign in

How people sign in decides which Docker network the app joins, and whether it may have a port:

| | Good for | `networks:` | `ports:` | Deploy |
|---|---|---|---|---|
| **1. Tinyauth in front:** Caddy shows the server's login page before anyone reaches the app | Apps with no login, or one you can switch off | `login-${COMPOSE_PROJECT_NAME}` | Remove it | `myapp,caddy,tinyauth` |
| **2. A "Sign in with Tinyauth" button:** the app has its own accounts, and you sign in to them with your Tinyauth login | Apps that support OpenID Connect (OIDC), often called "SSO" or "OAuth" | `stacks` | Optional | `myapp,tinyauth` |
| **3. The app's own login,** at an `https://` name | Everything else | `stacks` | Optional | `myapp` |
| **The app's own login,** only at a port | Apps that need no name | No `networks:` block | Keep it | `myapp` |

- **`login-myapp`** is a network for this app and Caddy alone. The deploy creates it, and Compose fills in the app's name.
- **`stacks`** is shared by Caddy, the Cloudflare tunnel, Tinyauth and all the apps with a login of their own. They can reach each other there, at addresses such as `http://ntfy:80`.

Never put an app that relies on Tinyauth on `stacks`. The other apps there could open it directly, without the login page.

An app with its own login can also go behind Tinyauth for extra protection, as Crafty does. People then sign in twice. For Gitea and Immich, [a setting](./login.md#let-an-app-sign-in-through-tinyauth) adds the button.

### 1. Tinyauth in front

Remove `ports:` from the app's Compose file and add this:

```yaml
services:
  myapp:
    labels:
      caddy: myapp.${DOMAIN}
      caddy.import: tinyauth_forwarder       # ask for the login first
      caddy.reverse_proxy: myapp:80          # the service above, and the port it listens on inside the container
networks:
  default:
    name: login-${COMPOSE_PROJECT_NAME}
    external: true
```

Then deploy `myapp,caddy,tinyauth`. [`app_users`](./login.md#decide-who-may-open-an-app) says who may open the app.

Anyone at home could use a published port to go around the login, so the deploy stops if there is one. If a port is meant to be open, such as SSH or a game server, list it in the same service:

```yaml
    ports:
      - "2222:22"
    x-open-ports: [2222]   # the port on the server, the left number above
```

Some apps can sign you in from a header. Tinyauth sends `Remote-User`, `Remote-Name`, `Remote-Email` and `Remote-Groups`. The email is the user's `email` in `vault_users`, or `<user>@<private domain>` if there is none. `Remote-Groups` is empty for people who sign in with a password.

### 2. A "Sign in with Tinyauth" button

The app sends you to Tinyauth to sign in, and then asks Tinyauth who you are. For that, the app and Tinyauth need to know each other's address and share a secret.

1. Make up the secret that the two share. Nobody gives it to you. This prints a random one:

   ```bash
   openssl rand -hex 32   # 32 random bytes, as 64 letters and digits
   ```

   Put it in the vault with `just edit vault --host pinas`:

   ```yaml
   vault_myapp_oidc_secret: "the text it printed"
   ```

   The deploy gives it to the app's Compose file as `${MYAPP_OIDC_SECRET}`: the same name without `vault_`, in capitals.

2. Write this in the app's Compose file. The app's documentation says what its own three options are called:

   ```yaml
   services:
     myapp:
       environment:
         OIDC_ISSUER_URL: https://auth.${DOMAIN}      # where Tinyauth is
         OIDC_CLIENT_ID: myapp                        # the app's name at Tinyauth
         OIDC_CLIENT_SECRET: ${MYAPP_OIDC_SECRET}     # the secret from step 1
       labels:
         caddy: myapp.${DOMAIN}                       # the app's own address
         caddy.import: strip_login_cookie             # don't pass your Tinyauth session on to the app
         caddy.reverse_proxy: myapp:8080              # the service above, and the port it listens on inside the container
   networks:
     default:
       name: stacks                                   # the network where the app can reach Tinyauth
       external: true
   ```

   Some apps have these options on a settings page instead. Enter the same three values there, with the real domain and secret.

3. Tell Tinyauth about the app, in the server's `vars.yml`:

   ```yaml
   tinyauth_config:
     oidc:
       clients:
         myapp:
           clientId: myapp
           clientSecret: "{{ vault_myapp_oidc_secret }}"   # the same secret; vars.yml uses its name in the vault
           name: My App
           trustedRedirectUris: ["https://myapp.pinas.example.com/oauth/callback"]   # the app's docs give this address; it must match exactly
   ```

4. Deploy `myapp,tinyauth`.

Every Tinyauth user can sign in this way, whatever `app_users` says. The app's own settings decide who gets an account.

### 3. The app's own login

This needs `caddy` in `stacks` and a [private domain](./web-access.md#give-the-host-a-private-domain). Add this to the app's Compose file, then deploy `myapp`:

```yaml
services:
  myapp:
    labels:
      caddy: myapp.${DOMAIN}
      caddy.import: strip_login_cookie       # don't pass your Tinyauth session on to the app
      caddy.reverse_proxy: myapp:8080        # the service above, and the port it listens on inside the container
networks:
  default:
    name: stacks
    external: true
```

### An app with several containers

The `networks:` block at the end of the file applies to every container in it, so an app can already reach its database. Only the container that people open gets the `caddy` labels.

Give each service a name that no other app uses, such as `myapp_db` and not `db`. Containers find each other by these names, and Caddy is on the networks of all the apps. With two services of the same name, a request can end up at the wrong one.

On `stacks`, the other apps can reach the database too, and only its password protects it. To keep it apart, put only the app on `stacks`:

```yaml
services:
  myapp:
    networks: [default, shared]   # default: the app's own network, which Compose makes
  myapp_db:                       # no networks: line, so it is only on the app's own network
    image: postgres:17.6
networks:
  shared:                         # write this instead of `default:`
    name: stacks
    external: true
```

## Keep its data backed up

Keep the app's data in `${FAST}/appdata/<app>` or `${PRIMARY}/appdata/<app>` ([which drive?](./drives.md)). Once [backups are on](./backups.md#switch-backups-on), they include it automatically.

The deploy stops for data in the app's own folder (`./data`), which is deleted when you remove the app. If data is already there, stop the app and [copy it](./drives.md#copy-a-folder-between-drives) to the new folder before you deploy. If the local backup is on, it also stops for data that the backup would miss, such as a named volume.

**If the app has a database**, such as Postgres or SQLite, it also needs a script that [exports it for the backup](./backups.md#dump-a-database).

If the app can make or download some data again, leave it out of the backup. Use the path inside the container:

```yaml
    volumes:
      - ${FAST}/appdata/myapp:/data
      - cache:/cache
    x-not-backed-up:
      - /data/thumbnails   # made again from the photos
      - /cache             # downloads
```

If the app's log says `permission denied`, it runs as a user that doesn't own its data folder, because Docker creates a missing folder as root. The app's docs say which user it runs as, often 1000. Create the folder for that user on the server before the first deploy:

```bash
sudo install -d -o 1000 -g 1000 /mnt/fast/appdata/myapp   # -d: a folder; -o, -g: its owner and group
```

If the folder is already there, change its owner. If a database has its files in a folder inside it, change only the app's own subfolder, because the database runs as another user:

```bash
sudo chown -R 1000:1000 /mnt/fast/appdata/myapp   # -R: also everything inside
docker restart myapp
```

## Give it a Homepage tile

Add these labels to the app, then deploy the app and `homepage` ([more about Homepage](../ansible/stacks/homepage/README.md)):

```yaml
    labels:
      homepage.name: My App
      homepage.icon: myapp                # a name from github.com/homarr-labs/dashboard-icons, or mdi-<icon>, si-<icon>
      homepage.href: https://myapp.${DOMAIN}
      homepage.description: What it does
```

## Give it a config file

Put the file in the app's folder and mount it. The label recreates the container when a deploy brings a changed file, which Docker doesn't notice by itself. It covers only files directly in the app's folder.

```yaml
    volumes:
      - ./app.toml:/etc/app.toml:ro
    labels:
      files-checksum: ${FILES_CHECKSUM}
```

Don't put a secret in the file, because a preview shows its contents. If the app can only read a secret from a config file, the deploy has to fill the secret in. `ansible/stacks/ntfy/` shows how: `server.yml.j2` is the file with a gap for the secret, and `before.yml` writes the finished file on the server.

## Run it on several servers

Add the app to `stacks` of each server. Each gets its own copy with its own data. If only a value is different, such as a port, put it in each server's `vars.yml` and [use it in the Compose file](#what-a-compose-file-can-use). If more is different, write the changes for one server in [`compose.<host>.yml`](#change-a-shipped-stack).

If an app has a main part on one server and an agent on the others, make those two apps, such as `myapp` and `myapp-agent`.

## Build it from source

If the app has no ready-made image, Compose can build it from a git repository:

```yaml
    build: https://github.com/you/app.git#<commit>
```

To update it, change the commit. With a branch name such as `#main`, every deploy builds the newest code, and you have no fixed version to go back to. A private repository needs [an extra step](./changing-the-code.md#build-from-a-private-repository).
