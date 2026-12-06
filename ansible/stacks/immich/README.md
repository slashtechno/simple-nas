# Immich

A photo and video library with smart search and face recognition ([Immich](https://immich.app)), at `https://immich.<each private domain>` and on a host port, with its own accounts.

## Turn it on

1. Add `immich` to the host's `stacks`.
2. The vault needs `vault_immich_db_password`. `just setup pinas` fills it.
3. Deploy, open Immich and create the admin account:

   ```bash
   just deploy immich --limit pinas   # this one stack, on the host pinas
   ```

The phone app connects to `http://<host>:2283` or to the Caddy name.

Optional:

- **An API key for the deploy:** `immich_sso_enabled`, `immich_job_concurrency`, `immich_transcode_policy` and `immich_accepted_video_codecs` are written through Immich's API at every deploy. Any of them needs `vault_immich_api_key`, an admin's API key with only the permissions `systemConfig.read` and `systemConfig.update`, made in Immich after its first start. `immich_port` must stay set.
- **Sign in with Tinyauth:** list `immich` after `tinyauth`, set `immich_sso_enabled: true` and put `vault_immich_oidc_secret` in the vault ([login.md](../../../docs/login.md)).
- **A public name:** a `cloudflared_ingress` entry with `service: http://immich_server:2283` ([web-access.md](../../../docs/web-access.md)). Add the name to `immich_extra_origins`, or Tinyauth refuses sign-ins from it.

## Data

- `immich_photos_dir` (primary drive): the photos and videos. The backup covers it.
- `immich_postgres_dir` (fast drive): the live database. The backup leaves it out, and `dump.sh` dumps it (`immich-db-*.sql.gz`) before each backup. The dump carries the albums, faces and every setting made in Immich.
- The machine-learning models are in a Docker volume and download again when missing.

Restore: [recover.md](../../../docs/recover.md). To move `immich_photos_dir` ([drives.md](../../../docs/drives.md)), copy the whole folder with the hidden `.immich` file in each subfolder: Immich refuses to start without them.

## Settings worth knowing

On a small host, run fewer jobs at once and pick a light transcode policy.

- `immich_job_concurrency`: queue name to jobs at once, such as `{thumbnailGeneration: 1, smartSearch: 1}`. A deploy sets only the queues named and overwrites a change made to them in Immich.
- `immich_machine_learning_memory_limit`: a cap such as `1g` for smart search and face detection, the heaviest jobs. On a Raspberry Pi it needs the memory cgroup ([host.md](../../../docs/host.md)).
- `immich_transcode_policy`, `immich_accepted_video_codecs`: which videos get a second, transcoded copy. Transcoding runs `ffmpeg` on the CPU, so `all` keeps a small host busy for hours. Under `required`, accepting `hevc` and `av1` stops copies of most phone video; HDR video still gets one.
- `immich_port`: `""` publishes no host port and leaves only the Caddy name.

Each policy is explained in the setting's comment: `just settings immich`.

Before raising the version in `compose.yml.j2`, read the [release notes](https://github.com/immich-app/immich/releases). The server and machine-learning images take the same version; change the Postgres and Valkey images only when the notes say so.

## If it breaks

### The deploy stops: a queue in `immich_job_concurrency` is not one Immich has

The message lists the real queue names. Use those.

### A policy change freed no space

Run Transcode Videos on All (Administration → Jobs) once. Immich then deletes the copies the policy does not need.

### The host slows down or runs out of memory during an import

Pause smart search and face detection on Administration → Jobs. Immich resumes every paused job at once when the import ends, so expect a burst of load; a lower `immich_job_concurrency` limits it.
