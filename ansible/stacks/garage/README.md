# Garage

[Garage](https://garagehq.deuxfleurs.fr) stores files for apps that use the S3 protocol, as a replacement for Amazon S3. Apps connect to it on port 3900. You make the buckets and keys on a web page at `https://garage.<private domain>`, behind the Tinyauth login.

## Turn it on

1. Check that the server's vault has `vault_garage_rpc_secret` and `vault_garage_admin_token`. `just setup pinas` adds them if they are missing. Then [turn the stack on](../README.md#turn-a-stack-on).
2. Tell Garage how much space it may use. You do this once, on the server ([Garage's quick start](https://garagehq.deuxfleurs.fr/documentation/quick-start/) explains more):

   ```bash
   docker exec garage /garage status                                 # shows the node ID
   docker exec garage /garage layout assign -z dc1 -c 1T <node ID>   # -z: a zone name; -c: the space Garage may use
   docker exec garage /garage layout apply --version 1               # make that layout live
   ```

3. Create buckets and access keys on the web page.

In an app, use the address `http://<server's address>:3900`, the region `garage`, and an access key with its secret. An app on the network `stacks` can also use `http://garage-cors-proxy:3900`. That is the address for a [public name](../../../docs/web-access.md#publish-a-public-hostname) too.

Never give the web page (`garage-webui`) a public name or a port. It has no login of its own, and whoever opens it can manage every bucket. Those are the people whom `app_users` names for `garage` or under `"*"` ([login.md](../../../docs/login.md#decide-who-may-open-an-app)).

Web pages on any site may send requests to the S3 port from a visitor's browser, but they still need a key. To limit which sites, change `cors/Caddyfile`.

## Data

- **`<primary drive>/appdata/garage/data`** has the contents of the files, cut into blocks. The backup copies it.
- **`<fast drive>/appdata/garage/meta`** has the metadata, which says which blocks make up which file. It is a running database, so the backup doesn't copy the folder. Garage exports it before each backup instead, to `garage-meta-*.tar.gz`.

One is useless without the other, so always move or restore them together. [recover.md](../../../docs/recover.md#garage) has the steps.

## If it breaks

### `<folder> has files but <folder> is empty`

The deploy found Garage's data but not its metadata, for example after you replaced the `fast` drive. It stops here because Garage would otherwise start as a new, empty store. If you still have the old `meta` folder, [copy it](../../../docs/drives.md#copy-a-folder-between-drives) to its new place. If not, [restore the metadata](../../../docs/recover.md#garage) from the backup. Then deploy again.

### rclone through a Cloudflare tunnel gets "Invalid signature"

Cloudflare changes a header that rclone has signed, `Accept-Encoding`. Set `sign_accept_encoding = false` for this remote in rclone's config.
