# Garage

S3-compatible object storage ([Garage](https://garagehq.deuxfleurs.fr)) with a web page for buckets and keys at `https://garage.<first private domain>`, behind the Tinyauth login, and the S3 API on a host port.

## Turn it on

1. Add `garage` to the host's `stacks`, after `caddy` and `tinyauth`. The host needs a `caddy_private_domains` entry: the web page holds the admin token and has no login of its own.
2. The vault needs `vault_garage_rpc_secret` and `vault_garage_admin_token`. `just setup pinas` fills both.
3. Deploy, then give the new node its storage, once ([Garage's quick start](https://garagehq.deuxfleurs.fr/documentation/quick-start/)):

```bash
just deploy garage --limit pinas                                  # this one stack, on the host pinas
docker exec garage /garage status                                 # on the host: shows the node ID
docker exec garage /garage layout assign -z dc1 -c 1T <node ID>   # -z: a zone name; -c: the space Garage may use
docker exec garage /garage layout apply --version 1               # make that layout live
```

4. Create buckets and access keys in the web page. Apps connect with a key pair and the region `garage`, at `http://<host>:3900` or through a `cloudflared_ingress` entry with `service: http://garage-cors-proxy:3900` ([web-access.md](../../../docs/web-access.md)).

Never give the web page a tunnel hostname or a host port.

## Data

- `garage_blocks_dir` (primary drive): the objects' blocks, plain files. The backup covers it.
- `garage_meta_dir` (fast drive): which blocks make which object. It is a live database that only root can read, so the backup leaves the folder out and `dump.sh` saves a Garage snapshot of it (`garage-meta-*.tar.gz`) before each backup.

The two belong together: move or restore them as a pair. Restore: [recover.md](../../../docs/recover.md).

## Settings worth knowing

- `garage_s3_port`: the S3 API's port on the host.
- `garage_cors_allowed_origins`: the proxy in front of the S3 API allows every origin. For browser requests with credentials, list the full origins, such as `["https://app.example.com"]`.

The rest: `just settings garage`.

## If it breaks

### The deploy stops: the blocks folder has files but the metadata folder is empty

Garage would start an empty cluster and orphan the blocks. Copy the old metadata folder over or restore its dump ([recover.md](../../../docs/recover.md)), then deploy again.

### rclone through a Cloudflare tunnel gets "Invalid signature"

Cloudflare rewrites the `Accept-Encoding` header, which rclone signs. Set `sign_accept_encoding = false` in the rclone remote.
