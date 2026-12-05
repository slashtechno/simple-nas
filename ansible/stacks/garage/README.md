# Garage

S3-compatible object storage, with a web UI for buckets and keys and a CORS proxy in front of the S3 API.

## Turn it on

1. Add `garage` to the host's `stacks`. It needs `caddy` and `tinyauth` in `stacks` and a `caddy_private_domains` entry: the web UI holds the admin token and has no login of its own.
2. The vault needs `vault_garage_rpc_secret` and `vault_garage_admin_token` (`just setup` fills both).
3. Deploy, then give the new node its storage once (Garage's [quick start](https://garagehq.deuxfleurs.fr/documentation/quick-start/)):

```bash
just deploy garage --limit pinas                                  # deploy this one stack to the host pinas
docker exec garage /garage status                                 # on the host: shows the node ID
docker exec garage /garage layout assign -z dc1 -c 1T <node ID>   # -z: a zone name; -c: the space Garage may use
docker exec garage /garage layout apply --version 1               # make that layout live
```

- **Web UI:** `https://garage.<first private domain>`, behind the Tinyauth login. Create buckets and access keys there. Never give it a tunnel hostname or a host port.
- **Apps** connect to the S3 API with region `garage` and a key pair from the UI: on the host at `garage_s3_port` (3900), or through a `cloudflared_ingress` entry with service `http://garage-cors-proxy:3900`.
- **CORS:** the proxy allows every origin. For browser requests with credentials, set `garage_cors_allowed_origins` to the full origins, such as `["https://app.example.com"]`.

## Restore

[Restore: Garage](../../../docs/backups.md#restore-garage).

<details>
<summary>Gotchas</summary>

- **Metadata and blocks travel together.** The metadata (`garage_meta_dir`, fast drive) says which blocks (`garage_blocks_dir`, primary drive) are which objects. The deploy stops if the blocks folder has files and the metadata folder is empty: Garage would start an empty cluster.
- **Backups:** the metadata is a live, root-owned database, so `dump.sh` saves a Garage snapshot of it (`garage-meta-*.tar.gz`) before each backup and the folder itself is left out.
- **rclone through a Cloudflare tunnel** gets "Invalid signature": Cloudflare rewrites the signed `Accept-Encoding` header. Set `sign_accept_encoding = false` in the rclone remote.

</details>
