# Immich

[Immich](https://immich.app) is a library for your photos and videos, with an app for your phone and accounts of its own. It is at `https://immich.<private domain>` and at `http://<server's address>:2283`. The phone app takes either address.

## Turn it on

[Turn the stack on](../README.md#turn-a-stack-on), then open Immich and create the admin account. It needs a random password for its database in the vault, `vault_immich_db_password`. `just setup pinas` makes it if it is missing.

You can then add:

- **[A "Sign in with Tinyauth" button](../../../docs/login.md#let-an-app-sign-in-through-tinyauth).** If you switch it off later, also turn OAuth off in Immich, under **Administration → Settings → Authentication**, because the deploy leaves it there.
- **[A public name](../../../docs/web-access.md#publish-a-public-hostname).** The `service` is `http://immich_server:2283`. If you use the button, add the address to `immich_extra_origins`, such as `["https://photos.example.com"]`, or Tinyauth refuses sign-ins from it.

When you [update Immich](../../../docs/deploy.md#update-an-image), change the images of Postgres and Valkey only if the [release notes](https://github.com/immich-app/immich/releases) say so.

## Data

- **`<primary drive>/appdata/immich/photos`** has the photos and videos. The local backup covers them. **The cloud backup doesn't, unless you [add the folder](../../../docs/backups.md#choose-what-is-backed-up).**
- **`<fast drive>/appdata/immich/postgres`** has the database, with the albums, the recognized faces and Immich's settings. The backup has an export of it instead of the folder, `immich-db-*.sql.gz` ([restore it](../../../docs/recover.md#immich)).

If you [move the photos](../../../docs/drives.md#move-an-apps-data), copy the whole folder. Immich won't start if the hidden file `.immich` is missing from one of its subfolders.

## Settings worth knowing

### Keep Immich's settings in `vars.yml`

You can change Immich's options on its page **Administration → Settings**. To have some of them in git, write those in `vars.yml` as `immich_settings`. Each deploy of Immich then sets them again, also when you changed them in Immich, and leaves the others alone.

This needs an API key, and so does the "Sign in with Tinyauth" button. As an admin in Immich, create a key that has only the permissions `systemConfig.read` and `systemConfig.update`. Put it in the server's vault as `vault_immich_api_key`. The deploy uses Immich's port 2283 for this, so keep it under `ports:`.

The names are the same as in the file you get from **Export as JSON** on Immich's settings page. This example makes Immich lighter for a small server:

```yaml
# config/host_vars/pinas/vars.yml
immich_settings:
  job:                                       # run one job of each kind at a time
    thumbnailGeneration: {concurrency: 1}
    smartSearch: {concurrency: 1}
    faceDetection: {concurrency: 1}
    videoConversion: {concurrency: 1}
  ffmpeg:
    transcode: required                      # copy only videos that a browser can't play; `disabled` copies none, `all` every one
    acceptedVideoCodecs: [h264, hevc, av1]   # the formats that count as playable
```

Making these video copies (transcoding) can keep a small server busy for hours. After you change `transcode` or `acceptedVideoCodecs`, run **Transcode Videos** on **All** once, under **Administration → Jobs**. Until then, the copies that Immich no longer needs still take up space.

If a large import slows the server down, pause smart search and face detection on the same page until it is done.
