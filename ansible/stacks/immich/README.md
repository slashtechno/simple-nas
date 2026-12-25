# Immich

[Immich](https://immich.app) is a library for your photos and videos, with search and face recognition, and an app for your phone. It is at `https://immich.<private domain>` and at `http://<server's address>:2283`, and it has accounts of its own.

## Turn it on

1. Check that the server's vault has `vault_immich_db_password`. `just setup pinas` adds it if it is missing.
2. [Turn the stack on](../README.md#turn-a-stack-on), open Immich and create the admin account.
3. In the phone app, enter one of the two addresses above.

You can then add:

- **A "Sign in with Tinyauth" button.** Set `immich_sso_enabled: true` ([steps](../../../docs/login.md#let-an-app-sign-in-through-tinyauth)). `immich` must come after `tinyauth` in `stacks`. The button works at the private name and at each address in `immich_extra_origins`. If you switch it off later, also turn OAuth off in Immich, under **Administration → Settings → Authentication**, because the deploy leaves it there.
- **[A public name](../../../docs/web-access.md#publish-a-public-hostname).** The `service` is `http://immich_server:2283`. If you use the button, add the address to `immich_extra_origins`, such as `["https://photos.example.com"]`, or Tinyauth refuses sign-ins from it.

## Data

- **`<primary drive>/appdata/immich/photos`** has the photos and videos. The backup on the backup drive covers them. The cloud backup does so only if you [add the folder](../../../docs/backups.md#choose-what-is-backed-up).
- **`<fast drive>/appdata/immich/postgres`** has the database, with the albums, the recognized faces and Immich's settings. The backup doesn't copy the folder, because it changes all the time. It has an export of the database instead (`immich-db-*.sql.gz`), made before each backup. [recover.md](../../../docs/recover.md#immich) shows how to restore it.
- The models for search and face recognition are in a Docker volume. They are not backed up, because Immich downloads them again.

To move the photos to another drive, follow [drives.md](../../../docs/drives.md#move-an-apps-data) and copy the whole folder. Immich won't start if the hidden file `.immich` is missing from one of its subfolders.

## Settings worth knowing

### Keep Immich's settings in `vars.yml`

You can change Immich's options on its page **Administration → Settings**. You can also write some of them in `vars.yml`, as `immich_settings`, to have them in git. Each deploy of Immich then sets those options again, also when you changed them in Immich. It leaves the others alone.

This needs an API key, and so does `immich_sso_enabled`. As an admin in Immich, create a key that has only the permissions `systemConfig.read` and `systemConfig.update`. Put it in the server's vault as `vault_immich_api_key`. The deploy uses Immich's port 2283 for this, so keep it under `ports:`.

The names are the same as in the file you get from **Export as JSON** on Immich's settings page. This example is for a small server. It runs fewer jobs at once and makes fewer copies of videos:

```yaml
# config/host_vars/pinas/vars.yml
immich_settings:
  job:
    thumbnailGeneration: {concurrency: 1}
    smartSearch: {concurrency: 1}
    faceDetection: {concurrency: 1}
    videoConversion: {concurrency: 1}
  ffmpeg:
    transcode: required                      # copy only videos that a browser can't play; `disabled` copies none, `all` every one
    acceptedVideoCodecs: [h264, hevc, av1]   # the formats that count as playable
```

Immich makes these copies (transcoding) on the processor, and `all` can keep a small server busy for hours. With `required` and the three formats above, most videos from phones need no copy. HDR videos still get one.

### Limit the memory of machine learning

Search and face recognition use the most memory. To limit them, set [`mem_limit`](../../../docs/host.md#cap-an-apps-memory) for `immich_machine_learning` in the Compose file.

### Fix the Homepage tile on a server without a private domain

The tile then links to a name that doesn't open. Make it link to the port:

```yaml
# config/stacks/immich/compose.pinas.yml
services:
  immich_server:
    labels:
      homepage.href: http://pinas:2283
```

### Update Immich

Read the [release notes](https://github.com/immich-app/immich/releases) and follow [Update an image](../../../docs/deploy.md#update-an-image). `immich_server` and `immich_machine_learning` must have the same version. Change the images of Postgres and Valkey only when the release notes say so.

## If it breaks

### `.../system-config answered 401, not 200`

The deploy could not read or write Immich's settings. If the number is 401 or 403, check `vault_immich_api_key`: it must be the key of an admin, with [both permissions](#keep-immichs-settings-in-varsyml). If the message begins with `PUT`, the key can read, so it lacks `systemConfig.update`, or Immich doesn't accept a value in `immich_settings`.

### A policy change freed no space

After you change `transcode` or `acceptedVideoCodecs`, the old copies are still there. Open **Administration → Jobs** and run **Transcode Videos** on **All** once. Immich then deletes the copies it no longer needs.

### The host slows down or runs out of memory during an import

Open **Administration → Jobs** and pause smart search and face detection until the import is done. When they start again they have a lot to catch up on, so also lower how many run at once, as in [the example above](#keep-immichs-settings-in-varsyml).
