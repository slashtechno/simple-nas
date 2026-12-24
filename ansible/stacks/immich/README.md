# Immich

A photo and video library with smart search and face recognition ([Immich](https://immich.app)), at `https://immich.<private domain>` and on a host port, with its own accounts.

## Turn it on

Check the vault has `vault_immich_db_password` (`just setup pinas` fills it), [turn the stack on](../README.md#turn-a-stack-on), open Immich and create the admin account. The phone app connects to `http://<host>:2283` or to the Caddy name.

Optional:

- **Sign in with Tinyauth:** `immich_sso_enabled: true`, with `immich` after `tinyauth` in `stacks` ([login.md](../../../docs/login.md#let-an-app-sign-in-through-tinyauth)). The sign-in button works on the private name and each `immich_extra_origins` entry. Switching the setting off leaves the sign-in block in Immich: clear it under Administration, Settings, Authentication.
- **A public name:** tunnel service `http://immich_server:2283`. Add the name to `immich_extra_origins`, or Tinyauth refuses sign-ins from it.

## Data

- `<primary drive>/appdata/immich/photos`: the photos and videos. The backup covers it.
- `<fast drive>/appdata/immich/postgres`: the live database. The backup leaves it out, and `dump.sh` dumps it (`immich-db-*.sql.gz`) before each backup. The dump carries the albums, faces and every setting made in Immich.
- The machine-learning models are in a Docker volume and download again when missing.

To move the photos ([drives.md](../../../docs/drives.md)), copy the whole folder with the hidden `.immich` file in each subfolder: Immich refuses to start without them.

## Settings worth knowing

Every option on Immich's Administration, Settings page can be set there, or kept in `vars.yml`: `immich_settings` takes the same options in the shape Immich exports them, and a deploy writes the ones you name through Immich's API, over a change made in Immich. It and `immich_sso_enabled` need `vault_immich_api_key`, an admin's API key with only the permissions `systemConfig.read` and `systemConfig.update`, made in Immich after its first start.

On a small host, run fewer jobs at once and make fewer video copies:

```yaml
# the host's vars.yml
immich_settings:
  job:
    thumbnailGeneration: {concurrency: 1}
    smartSearch: {concurrency: 1}
    faceDetection: {concurrency: 1}
    videoConversion: {concurrency: 1}
  ffmpeg:
    transcode: required                      # copy only videos a browser cannot play; `disabled` copies none, `all` every one
    acceptedVideoCodecs: [h264, hevc, av1]   # the codecs that count as playable
```

- Transcoding runs `ffmpeg` on the CPU, so `all` keeps a small host busy for hours. Under `required`, accepting `hevc` and `av1` stops copies of most phone video; HDR video still gets one.
- A memory limit for machine learning is `mem_limit` in the Compose file; on a Raspberry Pi it needs the memory cgroup ([host.md](../../../docs/host.md)).

On a host without Caddy, a Homepage tile links to a name that does not open. Give it the host port in `config/stacks/immich/compose.<host>.yml`:

```yaml
services:
  immich_server:
    labels:
      homepage.href: http://pinas:2283
```

Before raising the version in `compose.yml`, read the [release notes](https://github.com/immich-app/immich/releases). The server and machine-learning images take the same version; change the Postgres and Valkey images only when the notes say so.

## If it breaks

### A policy change freed no space

Run Transcode Videos on All (Administration → Jobs) once. Immich then deletes the copies the policy does not need.

### The host slows down or runs out of memory during an import

Pause smart search and face detection on Administration → Jobs. Immich resumes every paused job at once when the import ends, so expect a burst of load; a lower job concurrency limits it.
