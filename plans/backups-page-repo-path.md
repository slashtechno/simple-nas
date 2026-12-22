Status: active, run on pinas and pi4 with the deploy that mounts the local repository at its own path.

# Backups page: the local repository at its own path

The backups page mounts the local repository at `restic_repo_path` in place of `/repo`. Backrest keeps the address it first saw in its `data` volume and refuses a changed one, so on each host that runs the `backups` stack:

- [ ] `cd /opt/stacks/backups && docker compose down && docker volume rm backups_data`
- [ ] `just deploy backups --limit <host>`
- [ ] Both repositories list snapshots on the page, and a `touch` of the repository inside the container fails (read-only).
