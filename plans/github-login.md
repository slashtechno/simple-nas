# GitHub login next to the password login

> **Status: active plan. Delete this file when done; git history keeps it.** It records one owner's steps, not conventions: the rules are in AGENTS.md and the code.

Waiting on the owner. Goal: sign in to Tinyauth with the password or with GitHub as the same person ([rule](../docs/login.md#add-a-provider-login)).

Done: the vault user has an `email:`, the Copyparty admin logins and `app_users` use it, pi4 and pinas are deployed, and Immich and Gitea are linked to the new login.

1. Make the GitHub OAuth app (callback `https://auth.<private domain>/api/oauth/callback/github`) and put its id and secret in `tinyauth_config.oauth.providers.github` (secret in the vault).
2. Deploy: `just deploy tinyauth,copyparty,pics,immich,gitea --limit pinas`.
3. Check: sign in by password and by GitHub, and open Copyparty, Dozzle, pics and Immich each time.
