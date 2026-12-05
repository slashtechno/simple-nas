# Immich

Photo and video library (a Google Photos alternative), with a machine-learning container for smart search and faces.

## Turn it on

1. Add `immich` to the host's `stacks`. With Tinyauth sign-in, list it after `tinyauth`.
2. The vault needs `vault_immich_db_password` (`just setup` fills it).
3. Settings (`just settings immich`): photos go in `immich_photos_dir` (primary drive), Postgres in `immich_postgres_dir` (fast drive). The phone app connects to `immich_port` (2283) or the Caddy name `immich.<first private domain>`.
4. Deploy, open Immich and create the admin account.

```bash
just deploy immich --limit pinas   # deploy this one stack to the host pinas
```

- **Public access:** a `cloudflared_ingress` entry with service `http://immich_server:2283`.
- **Sign in with Tinyauth:** `immich_sso_enabled: true`, plus `vault_immich_oidc_secret` and `vault_immich_api_key` in the vault ([Sign in with Tinyauth](../../../docs/web-and-login.md#sign-in-with-tinyauth-oidc)). Add a tunnel hostname to `immich_extra_origins`, or Tinyauth refuses sign-ins from it.
- **Backups:** `dump.sh` dumps Postgres before each backup, and the live database folder is left out. Restore: [backups.md](../../../docs/backups.md#restore-immich-database).
- **Updates:** read the [release notes](https://github.com/immich-app/immich/releases) first. Server and machine learning use the same version. Change Postgres and Valkey only when the notes say so.

<details>
<summary>The API key, and moving the photos</summary>

- **The API key:** sign-in, job concurrency and transcoding are set through Immich's API on `immich_port` at every deploy. So `immich_port` cannot be `""` while any of them is set. Create the key in Immich after its first start: an admin's key with only `systemConfig.read` and `systemConfig.update`.
- **Moving `immich_photos_dir`** ([move one service's data](../../../docs/drives.md#move-one-services-data)): copy the whole folder, including the hidden `.immich` file in each subfolder (`library`, `thumbs`, `upload`, ...). Immich checks them at start and refuses to run without them ([system integrity](https://docs.immich.app/administration/system-integrity)).

</details>

## Memory

Immich keeps its job settings in its database, so the backup dump saves them. On a small host, run fewer jobs at once and pick a light transcode policy.

- **Jobs at once:** `immich_job_concurrency` maps a queue name to a number, for example `{thumbnailGeneration: 1, smartSearch: 1}`. Each deploy sets those queues only. A queue name Immich does not have stops the deploy and lists the real ones. The same settings are in the UI (Administration → Settings → Job Settings), and the next deploy overwrites a queue named here.
- **Heaviest jobs:** smart search and face detection. Pause them on Administration → Jobs during a large import. When the import ends, Immich resumes every paused job at once, so expect a burst of load.
- **Machine-learning limit:** `immich_machine_learning_memory_limit` (such as `1g`). On a Raspberry Pi it needs the memory cgroup ([memory limits](../../../docs/setup.md#memory-limits)).
- **Transcoding:** `immich_transcode_policy` and `immich_accepted_video_codecs` (their comments in `ansible/roles/stacks/defaults/main.yml` explain each policy). Transcoding runs `ffmpeg` on the CPU, so a policy that copies every video keeps the host busy for hours.

<details>
<summary>Transcode policy details</summary>

- A policy change frees nothing by itself. Run Transcode Videos on All (Administration → Jobs) once, and Immich removes the copies it no longer needs.
- Under `required`, listing `hevc` and `av1` in `immich_accepted_video_codecs` stops copies of most phone video. HDR and uncompressed audio still get one.
- A resolution or bitrate cap copies videos that already play only under `optimal` and `bitrate`.
- The same settings are in the UI at Administration → Settings → Video Transcoding.

</details>
