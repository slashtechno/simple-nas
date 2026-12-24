# Copyparty

File sharing in the browser, over WebDAV and in apps, with thumbnails for photos, video and RAW files ([Copyparty](https://github.com/9001/copyparty)), on a host port, with its own logins. Caddy is optional: with `caddy` and a private domain it adds `https://copyparty.<private domain>`, and single sign-on needs it.

## Turn it on

Give `copyparty_folders` a `"*"` entry that names your login and a `files` folder, as `config.example/host_vars/pi/vars.yml` does. Each login is an entry of `vault_users` ([login.md](../../../docs/login.md#add-a-user-or-change-a-password)); `just setup` made `you-dav` for this. Then [turn the stack on](../README.md#turn-a-stack-on). It serves `/files` to you. Tunnel service: `http://copyparty:3923`.

## Data

- Each folder's `dir`, by default `<copyparty_shared_dir>/<name>` on the primary drive, and `<fast drive>/appdata/copyparty/config`: the backup covers them. The config folder's root-only `copyparty` folder inside, which holds the share links and the salts of file-key links, is covered only with `backup_read_all_files_enabled`; without it, a restore breaks every link sent out.
- `hist` beside it, thumbnails and indexes: the backup leaves it out; Copyparty rebuilds them.
- `remotes` beside it, where `copyparty_remotes` are mounted: the backup leaves it out.

## Settings worth knowing

### Folders and logins

Copyparty serves each folder of `copyparty_folders` (the host's `vars.yml`) at `/<name>`, to the logins its `access` names. The `"*"` entry is no folder: its logins get their letters in every folder, on the plugged-in drives and on `copyparty_remotes`. It is required, with at least one login. `/` lists the folders a login may open. To add a folder or a login, edit them and deploy.

A login is a `vault_users` entry these settings name; an entry they do not name never reaches this host's Copyparty. The kind of entry decides where it signs in ([login.md](../../../docs/login.md#add-a-user-or-change-a-password)):

- **A plain entry** (`you-dav`, a friend, an app writing to its folder) is a Copyparty account: its name and `password` work on the host port, on a tunnel hostname, over WebDAV and in apps.
- **A `tinyauth_login` entry** (`you`) gets no Copyparty password. With `copyparty_sso_enabled` the login page signs it in on the private name; without it, the deploy stops for that name.

`you` and `you-dav` are two Copyparty accounts. For the same folders in the browser and over WebDAV, name both.

```yaml
copyparty_folders:
  "*": {access: {you-dav: A, you: A}}                                 # everything, everywhere; `you` only with copyparty_sso_enabled
  files: {}                                                           # /files, for the "*" logins only
  collab: {access: {friend1: rwmd, friend2: r}}                       # friend2 can only read
  apps/myapp/photos: {dir: /mnt/data/appdata/myapp/photos, access: {myapp: rwm}}   # an app's own data folder
  public: {access: {"*": r, "@acct": w}}                              # anyone reads, any login uploads
```

- The letters, the name rules, `dir` and `root` are in the setting's comment: `just settings copyparty_folders`.
- In a folder's `access`, `*` is everyone, signed in or not, wherever Copyparty is reachable without Tinyauth: the host port and a tunnel hostname. With `w`, `m`, `d` or `A`, strangers can change or remove files. `@acct` is every login above: the entries these settings name, and with single sign-on the `"*"` people of `app_users`. Neither may be in the `"*"` entry.
- To give an app a folder, set `dir` to a folder of the app's data, add a plain `vault_users` entry for the app, and point the app at `/<name>` through Copyparty; the app's Compose file gets the password [from that entry](../../../docs/login.md#add-a-user-or-change-a-password). Leave out `d`: without it Copyparty also refuses to overwrite a file.
- With `usb_automount_enabled`, plugged-in drives show at `/drives` for the `"*"` logins ([drives.md](../../../docs/drives.md)). `copyparty_drives_access: {otherhost: r}` opens them to another login too.
- A symlink in a served folder dangles inside the container, which sees only the folders it mounts. To serve another host folder without a deploy, bind-mount it onto an empty folder there. The mount lasts until a reboot or an unlock. With writes allowed, `rm -r` on the mount point deletes the host folder's files, so unmount first:

  ```bash
  sudo mount --bind -o ro <host folder> <served folder>/<name>          # ro: Copyparty cannot change it
  docker restart copyparty                                              # Copyparty sees the new mount
  sudo umount <served folder>/<name> && rmdir <served folder>/<name>   # undo
  ```
- A folder inside a locked encrypted folder shows empty until you unlock it ([encryption.md](../../../docs/encryption.md)).

### Sign in with Tinyauth

`copyparty_sso_enabled: true` puts the private name behind the Tinyauth login. It needs `caddy` and `tinyauth` in `stacks`, a private domain, and `vault_copyparty_idp_key` (`just setup pinas` fills it); deploy `tinyauth,copyparty`. The login page lets through the people these settings name and the `"*"` people of `app_users`; `copyparty` itself is never listed there ([login.md](../../../docs/login.md#decide-who-may-open-an-app)). Which login applies depends on where you connect:

| You connect to | Login |
|---|---|
| The host port, or a tunnel hostname | A plain entry's name and password (`you-dav`) |
| The private name, in a browser | The Tinyauth login page (`you`). Copyparty uses the Tinyauth user name |
| The private name, from WebDAV, rclone or a script | A `tinyauth_login` name and its password as HTTP Basic auth. A plain entry is refused there, and so is a person with a `totp` code: use the host port |

- A person signed in by Tinyauth sees the folders that name it, the ones open to `*` or `@acct`, and every folder if the `"*"` entry names it.
- A GitHub or Google sign-in carries the name at the provider, which must not equal another entry's name ([login.md](../../../docs/login.md)).
- A share link made on the private name asks for the Tinyauth login. Give out links made on the host port or the tunnel hostname.

### Show another server's folders

`copyparty_remotes` mounts storage elsewhere with rclone and serves it at `/<name>` to the `"*"` logins, with their letters where `writable` is true and read-only where it is not. The `rclone` key is a section of an rclone config, so it takes anything [rclone reaches](https://rclone.org/overview/). For another server's Copyparty, in this server's `vars.yml`:

```yaml
copyparty_remotes:
  pinas:                # served at /pinas
    writable: false     # true: this Copyparty offers upload, move and delete there
    rclone:
      type: webdav      # `http` instead (and no vendor line) reads about twice as fast and cannot write
      vendor: owncloud
      url: "http://pinas:3923"                                         # its tailnet name and Copyparty's port
      headers: "Cookie,cppwd={{ vault_users.otherhost.password }}"     # the password of a login there, read from its vault_users entry
      pacer_min_sleep: 0.01ms                                          # no pause between requests (Copyparty's rclone guide)
```

Then deploy `copyparty`. The other server needs no setting: it sees a normal login, and that login's letters there are the access control.

- **Which login.** The mount shows what the login may open there. `vault_users` is shared by every host, so one plain entry serves both sides: this server reads its password, as `vault_users.<login>.password`, and the other server's `vars.yml` names it:

  ```yaml
  copyparty_folders:
    files: {access: {otherhost: r}}         # rwmd to let it change files
  copyparty_drives_access: {otherhost: r}   # plugged-in drives too
  ```

- **`writable`.** Keep it `false` for a login that cannot write: with `true`, an upload looks done here and is then refused in the background.
- **Uploads.** A file waits in the `remotes` folder and is sent a few seconds later. While the remote is off, rclone keeps trying and every upload waits there, so that drive needs the room.
- **Search.** A remote has none here.
- **Passwords.** One with a comma or a semicolon does not work in `headers`.

### Add an SFTP listener or a mounted folder

`copyparty_extra_conf` is text added to Copyparty's config ([options](https://github.com/9001/copyparty#global-options)). A port or mount it needs goes in `config/stacks/copyparty/compose.override.yml`.

```yaml
# the host's vars.yml
copyparty_extra_conf: |
  [global]
    sftp: 3922          # an SFTP listener for a sync client
    sftp-pw
  [/backup]             # serve the folder mounted below at /backup
    /backup
    accs:
      r: you-dav   # the "*" entry does not reach a volume of your own, so name each login

# config/stacks/copyparty/compose.override.yml
services:
  copyparty:
    ports: ["3922:3922"]                        # "host:container"
    volumes:
      - /mnt/backup/stack-dumps:/backup:ro    # "host path:path in the container:ro" (read-only)
```

Mount one folder, never a whole drive: a drive root can hold `appdata` (passwords, tokens) and the backup repository.

### Fix the tile without Caddy

On a host without Caddy, a Homepage tile links to a name that does not open. Give it the host port in `config/stacks/copyparty/compose.<host>.yml`:

```yaml
services:
  copyparty:
    labels:
      homepage.href: http://pinas:3923
```

## If it breaks

### Copyparty keeps restarting after a deploy

Copyparty refuses a config it cannot read: a permission letter it does not know, two folders with `root: true`, a folder named `drives` beside the plugged-in drives, a remote named like a folder. The deploy checks only the logins, so read Copyparty's own message on the host:

```bash
docker logs --tail 30 copyparty   # --tail 30: the last 30 lines, where the refused line is named
```

### A remote's folder is empty or does not open

Its rclone container is not running, cannot reach the other server or cannot sign in. Its log says which:

```bash
docker logs --tail 30 copyparty-remote-<name>   # --tail 30: the last 30 lines
```

If the log says the folder is not empty, files were written while nothing was mounted: move them out of `<fast drive>/appdata/copyparty/remotes/mounts/<name>` on the host.
