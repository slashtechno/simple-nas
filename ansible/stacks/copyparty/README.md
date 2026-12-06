# Copyparty

File sharing in the browser, over WebDAV and in apps, with thumbnails for photos, video and RAW files ([Copyparty](https://github.com/9001/copyparty)), at `https://copyparty.<each private domain>` and on a host port.

## Turn it on

1. Add `copyparty` to the host's `stacks`, after `caddy`. The host needs a `caddy_private_domains` entry.
2. Put at least one login with `admin: true` in `vault_copyparty_accounts` (shape: `config.example/host_vars/pi/vault.yml`).
3. Deploy:

   ```bash
   just deploy copyparty --limit pinas   # this one stack, on the host pinas
   ```

As deployed it serves one folder, `/files`, to the admins. A public name is a `cloudflared_ingress` entry with `service: http://copyparty:3923` ([web-access.md](../../../docs/web-access.md)).

## Folders and logins

Copyparty serves each entry of `copyparty_folders` (the host's `vars.yml`) at `/<name>`, to the logins its `access` names and to every admin. The logins and their passwords are `vault_copyparty_accounts`. `/` lists the folders a login may open. To add a folder or a login, edit the two and deploy.

```yaml
copyparty_folders:                                                    # your list replaces the default, so keep `files`
  files: {}                                                           # /files, for the admins only
  collab: {access: {friend1: rwmd, friend2: r}}                       # friend2 can only read
  services/myapp/photos: {dir: "{{ myapp_photos_dir }}", access: {myapp: rwm}}   # an app's own data folder
  public: {access: {"*": r, "@acct": w}}                              # anyone reads, any login uploads
```

- The letters, the name rules, `dir` and `root` are in the setting's comment: `just settings copyparty_folders`.
- `*` is everyone, signed in or not, wherever Copyparty is reachable without Tinyauth: the host port and a tunnel hostname. With `w`, `m`, `d` or `A`, strangers can change or remove files. `@acct` is every login.
- To keep user names out of a tracked file, write `access: "{{ vault_copyparty_collab_access }}"` and put the mapping in the vault.
- To give an app a folder, set `dir` to a folder of the app's data, add a login for the app, and point the app at `/<name>` through Copyparty. Leave out `d`: without it Copyparty also refuses to overwrite a file.
- With `usb_automount_enabled`, plugged-in drives show at `/drives` for the admins ([drives.md](../../../docs/drives.md)).
- A symlink that someone with shell access puts in a folder shares its target.

### Sign in with Tinyauth

Copyparty keeps its own passwords. `copyparty_sso_enabled: true` puts the Caddy name behind the Tinyauth login, on the first private domain only. It needs `tinyauth` in `stacks` and `vault_copyparty_idp_key` (`just setup pinas` fills it). Which login applies depends on where you connect:

| You connect to | Login |
|---|---|
| The host port, or a tunnel hostname | Copyparty password |
| The Caddy name, in a browser | Tinyauth login page. Copyparty uses the Tinyauth user name |
| The Caddy name, from WebDAV, rclone or a script | The Tinyauth name and password as HTTP Basic auth. It fails for a user with a `totp` secret, and Copyparty-only passwords are refused |

- The Tinyauth user name must equal the Copyparty `user`, character for character. A Tinyauth user with no entry sees only the folders open to `*` or `@acct`.
- Leave out `pass` for a person who signs in only through Tinyauth.
- A GitHub or Google sign-in carries the name at the provider, which must not equal a `user` here ([login.md](../../../docs/login.md)).

## Data

- Each folder's `dir`, by default `<copyparty_shared_dir>/<name>` on the primary drive. The backup covers every one.
- `copyparty_config_dir` (fast drive): the generated config. The backup covers it, without the salts and certificate Copyparty makes again.
- `copyparty_hist_dir` (fast drive): thumbnails and indexes. The backup leaves it out; Copyparty rebuilds them.

Restore: [recover.md](../../../docs/recover.md).

## Settings worth knowing

- `copyparty_port`: the host port, which always asks for a Copyparty password.
- `copyparty_extra_conf`: text added to Copyparty's config for what the settings do not cover ([options](https://github.com/9001/copyparty#global-options)). A port or mount it needs goes in `config/stacks/copyparty/compose.override.yml`. An SFTP listener for a sync client:

  ```yaml
  copyparty_extra_conf: |   # in the host's vars.yml
    [global]
      sftp: 3922
      sftp-pw
  ```

  ```yaml
  # config/stacks/copyparty/compose.override.yml
  services:
    copyparty:
      ports: ["3922:3922"]                        # "host:container"
      volumes:
        - /mnt/backup/service-dumps:/backup:ro    # a read-only host folder: "host path:path in the container:ro"
  ```

  To serve that mounted folder, add a volume for it. A volume of your own gives no admin access, so name each admin:

  ```yaml
  copyparty_extra_conf: |
    [/backup]
      /backup
      accs:
        r: yourusername
  ```

  Mount one folder, never a whole drive: a drive root can hold `appdata` (passwords, tokens) and the backup repository.

The rest: `just settings copyparty`.

## If it breaks

### A share link asks for the Tinyauth login

With `copyparty_sso_enabled`, the whole Caddy name is behind the login. Give out links made on the host port or the tunnel hostname.

### WebDAV or rclone is refused on the Caddy name

With `copyparty_sso_enabled`, that name takes only Tinyauth names and passwords, and none with two-factor codes. Use the host port with the Copyparty password.

### A folder is empty

It is inside a locked encrypted folder. Unlock it ([encryption.md](../../../docs/encryption.md)); the unlock restarts Copyparty.
