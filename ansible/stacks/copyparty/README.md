# Copyparty

File sharing in the browser, over WebDAV and in apps, with thumbnails for photos, video and RAW files.

## Turn it on

1. Add `copyparty` to the host's `stacks`. It needs `caddy` in `stacks` and a `caddy_private_domains` entry: its web address is `copyparty.<private domain>`.
2. Put at least one login with `admin: true` in `vault_copyparty_accounts` (shape: `config.example/host_vars/pi/vault.yml`).
3. Deploy. The host port 3923 (`copyparty_port`) answers too, with Copyparty's own passwords.

```bash
just deploy copyparty --limit pinas   # deploy this one stack to the host pinas
```

- **Public access:** a `cloudflared_ingress` entry with service `http://copyparty:3923`.
- **Any other Copyparty option** (an FTP or SFTP listener, global options, more volumes) goes in `copyparty_extra_conf`. It is written to `extra.conf` beside the generated config ([config reference](https://github.com/9001/copyparty#global-options)). A port or mount it needs goes in `config/stacks/copyparty/compose.override.yml`.

## Folders and logins

Copyparty serves each folder in `copyparty_folders` (the host's `vars.yml`) at `/<name>`. A login in `vault_copyparty_accounts` (the vault) opens the folders that name it. `/` lists only the folders a login may open, unless one folder has `root: true`. The default is one folder, `files`, in `<copyparty_shared_dir>/files`, for the admins.

### Add a folder or a login

1. Add the folder to `copyparty_folders`, with `access: {login: letters}`.
2. Add each new login to `vault_copyparty_accounts`. Add `admin: true` for an admin.
3. Deploy.

```yaml
copyparty_folders:
  files: {}                                                           # /files, for the admins only
  collab: {access: {friend1: rwmd, friend2: rwmd}}                    # /collab
  team: {access: {friend2: A, friend1: r}}                            # friend1 can only read
  services/myapp/photos: {dir: "{{ myapp_photos_dir }}", access: {myapp: rwm}}  # an app's own folder
  public: {access: {"*": r, "@acct": w}}                              # anyone reads, any login uploads
```

- **Letters:** `r` read, `w` write, `m` move, `d` delete. `A` is all four, plus `a` (Copyparty's folder admin) and dotfiles. `g` downloads a file only with its exact link and shows no listing. Copyparty's docs explain `G` and `h`.
- **Admin** (`admin: true`): full access to every folder, so no `access` entry. With `usb_automount_enabled`, plugged-in drives show at `/drives` for the admins: read-only, or full with `usb_automount_writable` ([../../../docs/drives.md](../../../docs/drives.md#plugged-in-usb-drives)).
- **`*` and `@acct`:** `*` is everyone, signed in or not. `@acct` is every login, Tinyauth sign-ins included. Neither needs a `vault_copyparty_accounts` entry.
- **Public folders:** `*` is open wherever Copyparty is reachable without Tinyauth, including a tunnel hostname (it cannot be limited to a path). With `w`, `m`, `d` or `A`, strangers can change or remove files.
- **Your own list replaces the default whole:** write `files: {}` in it to keep the admins' folder. `copyparty_folders: {}` serves no folder.
- **Names in the vault:** write `access: "{{ vault_copyparty_collab_access }}"` and put the mapping in the vault, so the tracked file holds no user names.

<details>
<summary>Names, <code>dir</code>, <code>root</code>, and a folder for an app</summary>

- **Name:** letters, digits, `-` and `_`, with `/` between levels (`services/myapp/photos`). The first level is not `drives` or `shares`. A parent (`/services`, `/services/myapp`) opens read-only and lists its children, for the logins named in the children's `access` and the admins.
- **`dir`:** an absolute path on the host, created by the deploy. Default `<copyparty_shared_dir>/<name>` on the primary drive (`shared/` holds your own files). The backup covers every folder's `dir`.
- **`root: true`:** serves that folder at `/` instead of `/<name>`. Only one folder may have it. A folder inside it named like another folder, `shares` or `drives` is hidden.
- **Give an app a folder:** add the folder with `dir` set to a folder of the app's own data, add the app's login with its password to `vault_copyparty_accounts`, then point the app at `/<folder>` through Copyparty. The app does not mount the folder. Leave out `d`: without it Copyparty also refuses to overwrite a file.
- **Symlinks:** one that someone with shell access puts in a folder shares its target. Uploads and WebDAV create only regular files.

</details>

### Logins and Tinyauth

Copyparty keeps its own passwords (Tinyauth stores only hashes). `copyparty_sso_enabled: true` puts the web address behind the Tinyauth login, on the first private domain only. It needs `tinyauth` in `stacks` and `vault_copyparty_idp_key` (`just setup` fills it). Which login applies depends on where you connect:

| You connect to | Login |
|---|---|
| The host port (`http://<host>:3923`), or a tunnel hostname | Copyparty password (an account with a `pass`) |
| The Caddy name, SSO off | Copyparty password |
| The Caddy name, SSO on, in a browser | Tinyauth login page. Copyparty then uses the Tinyauth user name |
| The Caddy name, SSO on, from WebDAV, rclone or a script | The Tinyauth user name and password as HTTP Basic auth. It fails for a user with a `totp` secret, and Copyparty-only passwords are refused |

- **Who is who:** the Tinyauth user name must equal the Copyparty `user`, character for character.
- **No password:** leave out `pass` for a person who signs in only through Tinyauth. The deploy stops if that `user` is not a Tinyauth user name.
- **Not in the list:** a Tinyauth user with no entry in `vault_copyparty_accounts` sees only the folders open to `*` or `@acct`.
- **Two-factor or a Copyparty-only password:** use the host port ([two-factor limit](../../../docs/web-and-login.md#two-factor-codes-totp)).

<details>
<summary>Share links, provider logins, an SFTP listener</summary>

- **Share links** on the web address ask for the Tinyauth login too: Copyparty expects `/shares` to be open ([shares](https://github.com/9001/copyparty#shares)). Give out links from the host port or the tunnel hostname instead.
- **Provider logins:** Tinyauth names a GitHub or Google user by the name at the provider. That name must not equal a `user` in `vault_copyparty_accounts`.
- **An SFTP listener** for a sync client (WebDAV lacks the modtimes rclone needs). The login and its folder come from `vault_copyparty_accounts` and `copyparty_folders`.

  ```yaml
  copyparty_extra_conf: |   # in the host's vars.yml
    [global]
      sftp: 3922
      sftp-pw
  ```

  ```yaml
  # config/stacks/copyparty/compose.override.yml: publish the port ("host:container")
  services:
    copyparty:
      ports: ["3922:3922"]
  ```

</details>

### Show a read-only host folder

Mount the folder into the container with a `compose.override.yml`, then serve it with `copyparty_extra_conf`:

```yaml
# config/stacks/copyparty/compose.override.yml
services:
  copyparty:
    volumes:
      - /mnt/backup/service-dumps:/backup:ro   # "host path:path in the container:ro"
```

```yaml
# the host's vars.yml
copyparty_extra_conf: |
  [/backup]
    /backup
    accs:
      A: yourusername   # a volume of your own gives no admin access: name each admin
```

- **One folder only:** mount the folder, not the whole drive. A drive root can hold `appdata` (database passwords, tokens) and the restic repository. Never give a volume write access to either.
- **Locked folders:** a folder inside an [encrypted folder](../../../docs/encryption.md) looks empty until you unlock it; the unlock restarts Copyparty.

<details>
<summary>Quick, without a deploy</summary>

A symlink in a served folder dangles inside the container, so bind-mount the host folder onto an empty folder there. It lasts until a reboot or an unlock. With writes allowed, `rm -r` on the mount point deletes the host folder's files, so unmount first.

```bash
sudo mount --bind -o ro <host folder> <served folder>/<name>          # ro: Copyparty cannot write
docker restart copyparty                                              # Copyparty sees the new mount
sudo umount <served folder>/<name> && rmdir <served folder>/<name>   # undo
```

</details>
