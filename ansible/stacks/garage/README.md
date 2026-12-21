# Garage

S3-compatible object storage ([Garage](https://garagehq.deuxfleurs.fr)) with a web page for buckets and keys at `https://garage.<first private domain>`, behind the Tinyauth login, and the S3 API on a host port.

## Turn it on

1. Check the vault has `vault_garage_rpc_secret` and `vault_garage_admin_token` (`just setup pinas` fills both), then [turn the stack on](../README.md#turn-a-stack-on).
2. Give the new node its storage, once, on the host ([Garage's quick start](https://garagehq.deuxfleurs.fr/documentation/quick-start/)):

   ```bash
   docker exec garage /garage status                                 # shows the node ID
   docker exec garage /garage layout assign -z dc1 -c 1T <node ID>   # -z: a zone name; -c: the space Garage may use
   docker exec garage /garage layout apply --version 1               # make that layout live
   ```

3. Create buckets and access keys in the web page. Apps connect with a key pair and the region `garage`, at `http://<host>:<garage_s3_port>`. Tunnel service: `http://garage-cors-proxy:3900`.

The web page holds the admin token and has no login of its own: never give it a tunnel hostname or a host port. It opens to the people `app_users` names for `garage` or under `"*"` ([login.md](../../../docs/login.md#decide-who-may-open-an-app)).

The proxy in front of the S3 API allows every origin. For browser requests with credentials, list the full origins in `garage_cors_allowed_origins`, such as `["https://app.example.com"]`.

## Data

- `garage_blocks_dir` (primary drive): the objects' blocks, plain files. The backup covers it.
- `garage_meta_dir` (fast drive): which blocks make which object. It is a live database that only root can read, so the backup leaves the folder out and `dump.sh` saves a Garage snapshot of it (`garage-meta-*.tar.gz`) before each backup.

The two belong together: move or restore them as a pair ([recover.md](../../../docs/recover.md#garage)).

## If it breaks

### rclone through a Cloudflare tunnel gets "Invalid signature"

Cloudflare rewrites the `Accept-Encoding` header, which rclone signs. Set `sign_accept_encoding = false` in the rclone remote.
