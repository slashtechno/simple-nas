# Homebridge

[Homebridge](https://homebridge.io) adds devices to Apple Home that don't support it themselves. Its web page is at `http://<server's address>:8581`. It uses the server's network directly, because Apple Home couldn't find it otherwise, so it can't have an `https://` address.

After you [turn it on](../README.md#turn-a-stack-on), open that page at once and set your own password. Everyone on your home network can open the page, and until then they can sign in too. If it asks for a login before you have made one, that is `admin` with the password `admin`.

The settings, the plugins and the pairing with Apple Home are in `<fast drive>/appdata/homebridge`, which the backup covers.

If your devices show "No Response" when you are away, you need an Apple TV or HomePod at home. Apple Home reaches them only through one of those, and Tailscale can't replace it.
