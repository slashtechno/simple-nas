# Plan: refactor the whole repo

**Status: active plan, in progress. Done and deployed on both hosts: phase 0, phase 2 (resticprofile, the backups viewer), phase 3 (roles/stacks; Dozzle, ntfy, Homebridge), and in phase 4 Scrutiny, Homepage, Dockge, Crafty, Copyparty, Garage, the unlock page (its socket is the encryption role's) Tinyauth (its environment checked identical on both hosts), Gitea (its OIDC client from stacks/gitea/oidc-client.yml.j2), Immich (state checked identical), and pics and pdfquote as owner stacks in config/stacks (every setting kept), Caddy (labels, environment and networks checked identical; DNS unchanged), cloudflared, the two networks only Caddy shares, and backup coverage of every stack's *_DIR folders. Phase 4 done: cloudflared too (tunnel, rules, DNS and token unchanged). Phase 5 so far: the registry, plugin system, git_clone, compose_service, check_data_dirs, versions.yml and teardown's services half are gone; remove.yml, `just backups` and the dump cleanup added (deployed on both hosts, outputs checked unchanged). Phase 1 done (Dec 5): owner files in the gitignored config/ (config.example/ tracked), every default in its role (group_vars gone; every setting checked to resolve identically on both hosts), common+network merged into base, tools/secrets.py syncing config/ through host snapshots; check_vars.py kept, trimmed to the checks that still guard something; render.yml kept (its assertions are the stack and role coverage) and adapted. Alert test (Dec 5): alerts reach the phone, push included; pi4's ntfy is slow (10-20 s a publish, `database is locked` meanwhile) because pi4's app drive, a USB flash stick, is 100% full and a synced 4 KB write takes 3 s there. Owner frees space; Beszel (phase 8) is the disk-full alert. Phase 6 done (Dec 5): roles remove their own files when off, teardown.yml gone, tailscale_exit_node, tests/example.yml. Phase 7 done (Dec 5): the eight docs, per-stack READMEs, extending.md with the example owner stack, AGENTS.md, a test restore; plus the corruption protections: a daily disk check in base (ext4 and btrfs errors, kernel disk errors; repairs damaged btrfs files from the local backup, tested on pinas with a scratch image), ext4 drives `errors=remount-ro`, btrfs drives scrubbed monthly by btrfsmaintenance, `just disks`. Moving the P10 and T7 to btrfs is in plans/drive-migration.md. Final pass (Dec 5, deployed on both hosts): automatic repair only of files unchanged since the backup (tested on pinas), `.env` lines named after their settings, the backup viewer shows drive space and restore commands, two independent reviews' fixes (the extending.md secret path, restore of a file deleted before the last backup, the btrfs move). Next: phase 8, the owner's Beszel test, then the merge steps below.**

**Status details:** Work happens on the branch `refactor`, checked out in the worktree `../simple-nas-refactor`. This file is deleted when the branch merges.**

**Order of work:** 0, 2, 3, 4, 5, then 1 and 6 together, then 7 and 8. The config split waits until the stacks have taken the per-service defaults (ports, names, versions) out of `group_vars/all`, so only host-layer defaults move into roles.

**`main` is for rollback only.** After the first deploy from `refactor`, a deploy from `main` undoes it: the old cron jobs return, or an old compose file lands in a converted stack's folder. A hotfix is made on `refactor` and cherry-picked to `main`.

**At merge, in the main checkout (`../simple-nas`), before `git merge`:** the merge deletes the tracked owner files there, and `config/` is ignored, so it does not come along.
1. `cmp` each vault file against the worktree's copy in `config/`; they must be equal.
2. Copy the worktree's `config/` folder into the main checkout (`cp -Rp ../simple-nas-refactor/config .`).
3. Delete the old copies there: `ansible/group_vars/all/vault.yml`, `ansible/host_vars/*/vault.yml`, `ansible/inventory/hosts.yml` and the plugin leftovers `ansible/plugins/` and `ansible/group_vars/all/plugins.yml`. A vault left in `ansible/group_vars` would outrank `config/` and silently win.
4. Merge, then `just preview` both hosts: no changes.

For this refactor the owner lets Claude run host commands, previews and deploys, on three conditions: never destroy real user data, clean up scratch copies, and never print secrets. The one step the owner keeps is the Beszel test, which comes last.

## Why

The owner's grievances:

- Config is modeled, passed through, or impossible (a Tailscale exit node).
- The owner's config lives in the tool repo, so anyone else has to fork.
- Secrets work from one laptop only.
- The code can be read but not extended without an AI.
- There is no clear list of the options.
- There is no monitoring.
- The docs run to 36k words.
- There is too much hand-written code.
- Putting a Tinyauth-protected service on Cloudflare is awkward.
- The UX is poor.

Audits found that about 5,000 lines exist only because Ansible generates every compose file from a registry.

## The rule

Every part is either an established upstream tool with its own docs, or our own code short enough to read in one sitting. Simplicity does not override UX or maintainable DX. Backups stay safe throughout.

**The acceptance test, last:** with everything else done, docs included, the owner adds Beszel alone, from `docs/extending.md`, without an AI.

## End state

```
.gitignore                      # lists config/
config/                         # the owner's: gitignored here, optionally its own git repo
  inventory.yml                 # hosts; per host `stacks: [caddy, ntfy, immich]`
  group_vars/all/{vars,vault}.yml
  host_vars/<host>/{vars,vault}.yml
  stacks/<name>/compose.yml               # the owner's own apps
  stacks/<name>/compose.override.yml      # changes to a shipped stack (merged natively by Compose)
config.example/                 # the same shape, commented
ansible/
  site.yml                      # host roles, then the stacks role
  remove.yml                    # one stack: compose down, remove its folder; data stays
  roles/  base/ (common + network)  tailscale/  storage/  encryption/ (incl. the unlock page's host socket)
          pi/  zram/  watchdog/  backup/ (resticprofile)  stacks/ (the one generic deploy task)
          each: tasks/, defaults/main.yml (vars/main.yml for worked-out values); a role switched off removes its own files
  stacks/ _template/ caddy/ tinyauth/ cloudflared/ homepage/ dockge/ dozzle/ ntfy/ homebridge/ immich/
          gitea/ copyparty/ garage/ scrutiny/ crafty/ unlock-page/ beszel/ beszel-agent/
          each: compose.yml (image versions pinned here), .env.j2 (commented settings), setup.yml?, dump.sh?, README.md?
  tools/  setup.py  edit.py  secrets.py  settings.py  check_links.py  check_platforms.py (reads stacks/*/compose.yml)
  tests/  stacks.yml (render each .env.j2 from config.example and run `docker compose config`)
          layouts.yml (plus a pass with no drives and pi_enabled: false), encryption.yml, the script tests
docs/   setup.md  operate.md  backups.md  drives.md  encryption.md  web-and-login.md  troubleshooting.md  extending.md
.github/workflows/check.yml
```

### Decisions

- **Config:** owner config is the gitignored `config/`. No `ansible/group_vars/` remains: playbook-side `group_vars/all` outranks inventory-side, so tool defaults there would beat the owner's values. Every default lives once, in a role's `defaults/main.yml`: a shipped stack's settings in `roles/stacks/defaults/main.yml`, one section per stack (many are read by task files and other roles too, so inline defaults in `.env.j2` would split a stack's options across two places). Values worked out from settings are in a role's `vars/main.yml`.
- **Discoverability:**
  - No `meta/argument_specs.yml` (dropped Dec 5, reversible): a spec repeats each setting's description, which is the comment above its default that `just settings` prints, and AGENTS.md keeps each fact in one file.
  - A shipped stack's options are its section of `roles/stacks/defaults/main.yml`; its `.env.j2` shows which it reads. An owner stack's are its own `.env.j2`.
  - `just settings` prints every setting with its comment and each host's override.
  - Editor support comes free: the VS Code YAML extension validates compose files, and the Ansible extension covers the roles.
- **Secrets:**
  - The vault stays.
  - `tools/secrets.py` (~105 lines) stores timestamped snapshots on the hosts themselves: each host keeps its own vault, and the shared vault and inventory go on every host.
  - `just edit vault` and `just deploy` sync automatically. `just secrets push | pull | list | prune | wipe | diff` cover the rest.
  - No merging: a conflict is refused, and `--force` keeps the losing copy in history.
  - The vault password never leaves the laptops.
  - The same helper carries untracked `config/` files.
  - tailcat is the documented one-off for a new laptop when no host is reachable.
- **Other machines and CI:** clone, then `just secrets pull`, then supply `.vault-pass`. `docs/extending.md` has one CI example: a Tailscale action plus the vault password as a CI secret.
- **Stacks:**
  - The deploy copies the folder, renders `.env.j2` to a mode-0600 `.env`, runs `docker compose up -d`, then runs `setup.yml` if there is one.
  - Caddy names come from container labels. caddy-docker-proxy is already the mechanism; the owner's Dockge apps use it today.
  - Homepage tiles come from `homepage.*` labels.
  - App internals go in the app's own format: Immich's config file, Copyparty's conf, Tinyauth's env.
  - Garage keeps `--single-node` only while its layout is version 1; check pinas with `garage layout show`.
- **Public hostnames:** an explicit list per host, `cloudflared_ingress` ({hostname, service}), kept over the planned wildcard rule (decided Dec 5): a public name is then one line the owner writes, never a side effect of a label, so an admin UI cannot become public by a typo, and the live tunnel and DNS did not change. Private names stay on a separate domain behind Caddy.
- **Backups:**
  - resticprofile and systemd timers, with the **same path sets** as today, so restic's snapshot groups do not change.
  - Alerts come from the failure hook to ntfy, plus a ~15-line timer that alerts when the status file is too old, which catches a backup that never ran.
  - **Backup viewer:** a small hand-written read-only stack (hard limit ~300 lines) replacing today's ~880-line dashboard. It shows status per repository, what changed (`restic diff`), search (`restic find`), browse and download (`ls`, `dump`), every call with `--no-lock`, behind Tinyauth. No upstream UI was chosen: none has diff or search (checked December 2026). Zerobyte runs an exclusive-lock `check` daily and its login cannot be switched off; Backrest is unmaintained since July 2026, and both have destructive buttons.
- **Monitoring:** a Beszel hub and agents, as stacks, alerting to ntfy, signing in through Tinyauth.
- **Homepage:** one combined page. Its tiles are the `homepage.*` labels of every host's containers, read at deploy by `docker inspect --format '{{json .Config.Labels}}'` (labels only). No socket proxy: Homepage's status badge inspects containers, which would show their environment, secrets included, to anything that reaches the proxy.

## Deleted by the end

- **The registry and generation:**
  - `group_vars/all/services.yml`, `derived.yml`, `versions.yml`, `defaults.yml` and every `defaults-*.yml`
  - `plugins.yml`
  - `roles/compose_service`
  - every `docker-compose.yml.j2`
- **Service roles** (each becomes a stack): caddy, cloudflared, cloudflare_zone_records, copyparty, dockge, dozzle, garage, gitea, homebridge, homepage, immich, ntfy, scrutiny, tinyauth. Also the unlock page's container half.
- **The plugin system:**
  - `plugins/` (Crafty becomes a stack), `plugin-template/`, `plugins_prepare.yml`, `update_plugins.yml`
  - `roles/git_clone` (Compose builds from a git URL)
  - `tests/plugins.sh`, `tests/fixture-plugin`, `tests/load_plugin_entries.yml`
- **Backups:**
  - `roles/backup_status` and its test (replaced by the backup viewer)
  - the backup and check shell templates, `backup-paths.txt.j2`, `status-report.j2`, `mount-guards.j2`, the per-target exclude templates, `find_uncovered.yml`
- **Teardown and checks:**
  - `teardown.yml`, `teardown_service.yml`, `check_data_dirs.yml`
  - `tests/render.yml`, `check_keys.yml`, `copyparty_refuse.yml`, `precedence.sh`
  - `tools/check_vars.py`
- **Owner files leave git:** `group_vars/all/vars.yml`, `host_vars/pi4/`, `host_vars/pinas/`, `inventory/`. Their history stays: the owner judged them not sensitive.
- **Docs:** the twelve current files and `ansible/README.md`, replaced by the eight above. `docs/research/config-and-tooling.md` is deleted.

**Kept from that list, with the reason (Dec 5):**
- `tests/render.yml` with `check_keys.yml` and `copyparty_refuse.yml`: its assertions cover role and stack logic that no other test reaches; `tests/example.yml` adds the config.example render the plan asked for.
- `tools/check_vars.py`, trimmed to three checks: one default per setting, every vault name and every `undef` setting shown in config.example.
- `roles/cloudflare_zone_records`: the shared Cloudflare record read that the caddy and cloudflared stacks both call.
- `backup/tasks/find_uncovered.yml` and `templates/mount-guards.j2`: the coverage check and the backup scripts' mount guards use them.
- No `_template` stack in `ansible/stacks/`: the template is `config.example/stacks/example/`, an owner stack, so no glob over the shipped stacks picks it up.

## Phases

Every phase ends with `just check`, then the owner's `just preview` on each host, then a deploy.

| # | Phase | The owner, by hand | Deletes |
|---|---|---|---|
| 0 | **Baseline.** Freeze data paths until the end. The restic password is already in the owner's normal Bitwarden vault. | (Claude) a test restore into a scratch folder with today's setup, then delete it; save each host's snapshot list and backup path lists to `scratch/` | nothing |
| 1 | **Config split and sync.** Create `config/`, move the owner's files, add `secrets.py`, move defaults into roles. | Preview shows **no changes** on either host: the proof the move was lossless | owner files from git, the `defaults*` files, `check_vars.py`, `precedence.sh` |
| 2 | **Backups, before any stack moves.** resticprofile runs beside the old jobs, against a scratch repository, at another hour, under the same flock, calling today's dump script. Work through the checklist below. | Restore from the scratch repository. At cutover, one deploy points the profile at the real repositories and disables the old cron; first forget with `--dry-run`; restore from the first real snapshot. | after one clean week: the old backup templates and cron lists |
| 3 | **Stack engine and pilot.** `roles/stacks`, `_template`, `docs/extending.md`; Dozzle, ntfy and Homebridge; trial the wildcard tunnel on ntfy. | Preview and deploy (Claude) | three roles and their registry entries |
| 4 | **Remaining stacks,** each keeping its compose project name and folder so containers and volumes carry over. Order: Scrutiny, Homepage, Dockge, Crafty, Copyparty, Gitea, Garage, the unlock page, Tinyauth, Caddy, cloudflared, Immich last. Each database stack's `dump.sh` moves with it. | Preview each; `garage layout show` before Garage; a dump and backup run after each database stack (Claude) | each role, template and docs section as it moves |
| 5 | **Remove the framework.** Add `remove.yml`, `tests/stacks.yml`, `just backups`, the stale-status timer. | Break a scratch run: a failure alert and a stale alert both arrive | the registry, `derived.yml`, `versions.yml`, the plugin system, `compose_service`, `git_clone`, teardown, `render.yml`, `backup_status` |
| 6 | **Host layer.** Merge `base`; each role removes its own files when off (teardown.yml goes); Tailscale exit-node setting (sysctl plus `tailscale set`); the example-config test (tests/example.yml, a host with only a folder for a drive). | Preview shows only the intended changes | `common`, `network` |
| 7 | **Docs and close.** The eight docs, rewritten AGENTS.md, the CI example. | A final test restore (Claude) | the old docs |
| 8 | **The owner's test.** Everything above is done and deployed. | **The owner adds Beszel alone, from `docs/extending.md`, without an AI.** Then they judge readability, and the branch merges. | this plan |

## Backup acceptance checklist (phase 2)

Every item is shown in the scratch repository before cutover. An item resticprofile cannot do keeps its few lines of bash, as a hook.

1. Refuse to run on an unmounted data drive (`mountpoint -q <mount>/.`).
2. Keep the flock shared with `unlock.sh --lock`.
3. Keep the `cap_dac_read_search` restic copy.
4. Treat exit code 3 as partial and alert on it.
5. Prune only after a successful backup.
6. Keep old dumps when one dump fails.
7. Keep only `gocryptfs.conf` from each encrypted copy.
8. Never overwrite the rclone token.
9. Keep the same password file behaviour.
10. Use the same host and path set, so no new snapshot group starts.

## Risks to settle early

- **Phase 1:** a value read across hosts (`hostvars`) disappears once defaults move into roles. Homepage's tiles come from labels (done), so only its fallback for services still in the registry reads `hostvars`, until phase 5.
- **Phase 4:** renaming a compose project recreates its volumes. Keep every name.
- **Done (phase 4):** apps behind Tinyauth are on `login_network`, shared only with Caddy; Dockge, whose own login is off, has `admin_network` to itself. Each such stack's `.env.j2` refuses to render without Tinyauth and Caddy. Tinyauth's per-app user limits (`service_users`) still read the registry: when Tinyauth becomes a stack, a stack must be able to name its users (its label provider).
- **Phase 3:** the wildcard tunnel makes "public" one label away. Prove the guard that keeps admin UIs private before relying on it.
