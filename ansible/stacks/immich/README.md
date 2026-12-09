# Immich

A photo and video library with smart search and face recognition ([Immich](https://immich.app)), at `https://immich.<each private domain>` and on a host port, with its own accounts.

## Turn it on

Check the vault has `vault_immich_db_password` (`just setup pinas` fills it), [turn the stack on](../README.md#turn-a-stack-on), open Immich and create the admin account. The phone app connects to `http://<host>:<immich_port>` or to the Caddy name.

Optional:

- **Sign in with Tinyauth:** `immich_sso_enabled: true`, with `immich` after `tinyauth` in `stacks` ([login.md](../../../docs/login.md#let-an-app-sign-in-through-tinyauth)). The sign-in button works on every private domain and each `immich_extra_origins` entry. Switching the setting off leaves the sign-in block in Immich: clear it under Administration, Settings, Authentication.
- **A public name:** tunnel service `http://immich_server:2283`. Add the name to `immich_extra_origins`, or Tinyauth refuses sign-ins from it.

## Data

- `immich_photos_dir` (primary drive): the photos and videos. The backup covers it.
- `immich_postgres_dir` (fast drive): the live database. The backup leaves it out, and `dump.sh` dumps it (`immich-db-*.sql.gz`) before each backup. The dump carries the albums, faces and every setting made in Immich.
- The machine-learning models are in a Docker volume and download again when missing.

To move `immich_photos_dir` ([drives.md](../../../docs/drives.md)), copy the whole folder with the hidden `.immich` file in each subfolder: Immich refuses to start without them.

## Settings worth knowing

`immich_sso_enabled`, `immich_job_concurrency`, `immich_transcode_policy` and `immich_accepted_video_codecs` are written through Immich's API at every deploy. Any of them needs `vault_immich_api_key`, an admin's API key with only the permissions `systemConfig.read` and `systemConfig.update`, made in Immich after its first start, and `immich_port` must stay set.

On a small host, run fewer jobs at once and pick a light transcode policy (`just settings immich` explains each policy).

- `immich_job_concurrency`: a deploy sets only the queues named and overwrites a change made to them in Immich.
- `immich_machine_learning_memory_limit`: on a Raspberry Pi it needs the memory cgroup ([host.md](../../../docs/host.md)).
- `immich_transcode_policy`, `immich_accepted_video_codecs`: transcoding runs `ffmpeg` on the CPU, so `all` keeps a small host busy for hours. Under `required`, accepting `hevc` and `av1` stops copies of most phone video; HDR video still gets one.

Before raising the version in `compose.yml.j2`, read the [release notes](https://github.com/immich-app/immich/releases). The server and machine-learning images take the same version; change the Postgres and Valkey images only when the notes say so.

## If it breaks

### A policy change freed no space

Run Transcode Videos on All (Administration → Jobs) once. Immich then deletes the copies the policy does not need.

### The host slows down or runs out of memory during an import

Pause smart search and face detection on Administration → Jobs. Immich resumes every paused job at once when the import ends, so expect a burst of load; a lower `immich_job_concurrency` limits it.
