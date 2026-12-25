# Homebridge

[Homebridge](https://homebridge.io) adds devices to Apple Home that don't support it themselves. Its web page is at `http://<server's address>:8581`.

It uses the server's network directly, because Apple Home couldn't find it otherwise. Caddy and the Cloudflare tunnel therefore can't reach it, and it has no `https://` address.

## Turn it on

1. [Turn the stack on](../README.md#turn-a-stack-on).
2. Open `http://<server's address>:8581` and sign in as `admin` with the password `admin`. Change the password at once, because everyone on your home network can open this page.
3. Set the HomeKit PIN and add plugins on the web page.

## Data

`<fast drive>/appdata/homebridge` has the settings, the plugins and the pairing with Apple Home. The backup covers it.

## If it breaks

### Accessories show "No Response" away from home

Away from home, Apple Home reaches your devices only through an Apple TV or HomePod in your house. Tailscale can't replace that.
