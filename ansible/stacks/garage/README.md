# Garage

[Garage](https://garagehq.deuxfleurs.fr) stores files for apps that use the S3 protocol, as a replacement for Amazon S3. You make the buckets and keys on a web page at `https://garage.<private domain>`.

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on). It needs two random secrets in the vault, `vault_garage_rpc_secret` and `vault_garage_admin_token`. `just setup pinas` makes them if they are missing.
2. Tell Garage how much space it may use. You do this once, on the server:

   ```bash
   docker exec garage /garage status                                 # shows the node ID
   docker exec garage /garage layout assign -z dc1 -c 1T <node ID>   # -z: a zone name; -c: the space Garage may use
   docker exec garage /garage layout apply --version 1               # make that layout live
   ```

3. Create buckets and access keys on the web page.

In an app, use the address `http://<server's address>:3900`, the region `garage`, and an access key with its secret. An app on the network `stacks` can also use `http://garage-cors-proxy:3900`, which is the `service` for a [public name](../../../docs/web-access.md#publish-a-public-hostname) too.

**Never give the web page (`garage-webui`) a public name or a port.** It has no login of its own, and whoever opens it can manage every bucket.

Any website may send requests to the S3 port from a visitor's browser, but it still needs a key. To limit which sites may, change `cors/Caddyfile`.

If rclone gets "Invalid signature" through a Cloudflare tunnel, set `sign_accept_encoding = false` for this remote in rclone's config. Cloudflare changes a header that rclone has signed.

## Data

- **`<primary drive>/appdata/garage/data`** has the contents of the files, cut into blocks. The backup copies it.
- **`<fast drive>/appdata/garage/meta`** says which blocks make up which file. It is a running database, so the backup has an export of it instead, `garage-meta-*.tar.gz`.

One is useless without the other, so always move or [restore](../../../docs/recover.md#garage) them together.
