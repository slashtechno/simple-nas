# Copyparty

[Copyparty](https://github.com/9001/copyparty) shares the files on your server in the browser, over WebDAV and in apps. It has its own logins and opens at `http://pinas:3923`. With `caddy` and a private domain, it also opens at `https://copyparty.<private domain>`.

## Turn it on

1. Choose what to share, in the server's `vars.yml`. This gives you one folder at `/files`:

   ```yaml
   copyparty_folders:
     "*": {access: {you-dav: A}}   # you may do everything in every folder
     files: {}
   ```

   `you-dav` is a login that `just setup` made. Its password is in [`vault_users`](../../../docs/login.md#add-a-user-or-change-a-password).
2. [Turn the stack on](../README.md#turn-a-stack-on).

To give it a public name, use the tunnel service `http://copyparty:3923`.

## Data

- **Your files** are in `<primary drive>/shared/<folder>`, unless you choose another place. The backup covers them.
- **`<fast drive>/appdata/copyparty/config`** holds the settings and share links. The backup covers it.
- **`hist` and `remotes`,** beside `config`, hold thumbnails and other servers' files. The backup leaves them out.

## Settings worth knowing

### Folders and logins

`copyparty_folders` lists the folders. Each one opens at `/<name>`, for the logins under its `access`:

```yaml
copyparty_folders:
  "*": {access: {you-dav: A}}                           # not a folder: these logins may open every folder
  files: {}                                             # only for the logins above
  collab: {access: {friend1: rwmd, friend2: r}}         # friend2 can only read
  apps/myapp/photos: {dir: /mnt/data/appdata/myapp/photos, access: {myapp: rwm}}   # an app's own folder
  public: {access: {"*": r}}                            # anyone can read, without a login
```

The letters are `r` read, `w` write, `m` move, `d` delete and `A` everything. The setting's comment has the rest: `just settings copyparty_folders`.

- **The `"*"` entry is required** and must name at least one login. These logins also get the [plugged-in drives](../../../docs/drives.md#mount-plugged-in-usb-drives) at `/drives` and [other servers' folders](#show-another-servers-folders).
- **A login** is an entry in `vault_users`. Only the ones you name here can sign in.
- **`"*"` inside a folder's `access` means everyone,** including strangers if Copyparty has a public name. Never give it `w`, `m`, `d` or `A`, or they can add, change or delete files. `"@acct"` means everyone who is signed in.
- **`dir`** shares a folder from anywhere on the server. Without it, the folder is `<primary drive>/shared/<name>`. A symbolic link to a place outside the shared folder does not work, but you can [show another folder there for a while](#show-another-folder-without-a-deploy).
- **A name can have several levels,** such as `apps/myapp/photos`. Copyparty then also shows read-only pages for `/apps` and `/apps/myapp`, so you can click your way down.
- **To let an app use a folder,** add an entry for it to `vault_users`, name it in the folder's `access` and give the app the address `/<name>`. Its Compose file can [read the password from the entry](../../../docs/login.md#add-a-user-or-change-a-password). Without `d`, the app can't overwrite files either.
- **A folder inside a locked [encrypted folder](../../../docs/encryption.md)** looks empty until you unlock it.

### Sign in with Tinyauth

With `copyparty_sso_enabled: true`, Copyparty's private name uses the Tinyauth login page. You need the `caddy` and `tinyauth` stacks, a private domain, and `vault_copyparty_idp_key`, which `just setup pinas` adds to the vault.

Name the people in `copyparty_folders`, using their `tinyauth_login` entry from `vault_users`. To have the same folders in the browser and over WebDAV, name both of your logins:

```yaml
copyparty_folders:
  "*": {access: {you: A, you-dav: A}}
```

Then deploy `tinyauth,copyparty`. Which login you use depends on the address:

| Address | Login |
|---|---|
| `https://copyparty.<private domain>`, in a browser | The Tinyauth login page, as `you` |
| The same address, from WebDAV or a script | The name and password of `you`. This doesn't work if `you` has a two-factor code. |
| `http://pinas:3923`, or a public name | Copyparty's own login, as `you-dav` |

- The people under `"*"` in `app_users` get past the login page too, but see only the folders that name them or are open to everyone. Don't list `copyparty` itself in `app_users`.
- A share link made on the private name asks for the Tinyauth login. To share with others, make the link at the port or the public name.

### Show another server's folders

`copyparty_remotes` shows files from somewhere else at `/<name>`, for the logins under `"*"`. It uses rclone, so it works with [anything rclone supports](https://rclone.org/overview/). For the Copyparty on another server:

1. Add a login for this server to the shared `vault_users`, such as `otherhost`, with only a password.
2. In the `vars.yml` of the server that has the files, say what this login may open:

   ```yaml
   copyparty_folders:
     files: {access: {otherhost: r}}         # rwmd: may also change files
   copyparty_drives_access: {otherhost: r}   # optional: its plugged-in drives too
   ```

3. In the `vars.yml` of the server that shows them:

   ```yaml
   copyparty_remotes:
     pinas:                # opens at /pinas
       writable: false     # true: allow uploads, moves and deletes
       rclone:
         type: webdav
         vendor: owncloud
         url: "http://pinas:3923"
         headers: "Cookie,cppwd={{ vault_users.otherhost.password }}"   # the password can't contain a comma or semicolon
         pacer_min_sleep: 0.01ms                                        # no pause between requests
   ```

4. Deploy `copyparty` on both servers.

Set `writable: true` only if the login may write on the other server. Otherwise uploads seem to work here, and are refused in the background.

Uploads are kept in the `remotes` folder and sent a few seconds later. While the other server is off they wait there, so the fast drive needs room for them. You can't search in these folders.

### Add an SFTP listener or a mounted folder

`copyparty_extra_conf` adds [any other Copyparty option](https://github.com/9001/copyparty#global-options). If the option needs a port or a folder from the server, add that in `config/stacks/copyparty/compose.override.yml`. This example turns on SFTP and shares the database dumps:

```yaml
# the server's vars.yml
copyparty_extra_conf: |
  [global]
    sftp: 3922          # the port for SFTP
    sftp-pw             # sign in with a password
  [/backup]             # the address
    /backup             # the folder inside the container
    accs:
      r: you-dav        # name every login: the "*" entry does not apply here
```

```yaml
# config/stacks/copyparty/compose.override.yml
services:
  copyparty:
    ports: ["3922:3922"]
    x-open-ports: [3922]    # needed if you use the Tinyauth sign-in: this port skips its login page
    volumes:
      - /mnt/backup/stack-dumps:/backup:ro    # ro: read-only
```

Mount only the folder you need. A whole drive can include `appdata`, with your apps' passwords, and the backups.

### Show another folder without a deploy

To share one more folder for a short time, make it appear inside a folder that Copyparty already shows. Linux calls this a bind mount. On the server:

```bash
sudo mkdir /mnt/primary/shared/files/trip                                  # an empty folder inside a shared one
sudo mount --bind -o ro /mnt/primary/trip /mnt/primary/shared/files/trip   # the folder to show, then where; ro: read-only
docker restart copyparty                                                   # it sees the new mount only after a restart
```

This lasts until the server restarts. If the shared folder is in an [encrypted folder](../../../docs/encryption.md), undo it before you lock that one, or the lock fails. To undo it:

```bash
sudo umount /mnt/primary/shared/files/trip
sudo rmdir /mnt/primary/shared/files/trip   # rmdir deletes only an empty folder
docker restart copyparty                     # until then, Copyparty still has the folder
```

Never use `rm -r` on such a folder. If you left out `ro`, that deletes the real files. For a folder that you always want to share, use `dir` above.

### Fix the tile without Caddy

Without Caddy, the Homepage tile links to an address that does not open. Point it at the port, in `config/stacks/copyparty/compose.<host>.yml`:

```yaml
services:
  copyparty:
    labels:
      homepage.href: http://pinas:3923
```

## If it breaks

### Copyparty keeps restarting after a deploy

Copyparty found a mistake in its settings, such as a permission letter it doesn't know, or a remote with the same name as a folder. Its log names the line:

```bash
docker logs --tail 30 copyparty   # --tail 30: the last 30 lines
```

### A remote's folder is empty or does not open

Each remote has a container of its own. Its log says whether it can't reach the other server or can't sign in:

```bash
docker logs --tail 30 copyparty-remote-<name>
```

If the log says the folder is not empty, files were written on this server while the other one was not connected. rclone won't cover them up, so move them away. Stop the container first, or you may move the other server's files instead. With `/mnt/fast` and `/mnt/primary` as the drives with the roles `fast` and `primary`:

```bash
docker stop copyparty-remote-<name>
sudo findmnt /mnt/fast/appdata/copyparty/remotes/mounts/<name>   # must print nothing before you go on
sudo mv /mnt/fast/appdata/copyparty/remotes/mounts/<name> /mnt/primary/<name>-leftover
docker start copyparty-remote-<name>   # makes the folder again and connects
```

If `findmnt` prints a line, the other server's files are still connected. Disconnect them with `sudo umount` and the same path, then check again.

Then look in `/mnt/primary/<name>-leftover` for uploads that the other server doesn't have, and upload those again.
