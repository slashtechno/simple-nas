# Troubleshooting

Find the message or symptom below, and follow the link to the page that explains it. It is quickest to search this page for a few words of the message. `<mount>`, `<name>` and `...` stand for the parts that differ each time.

If your message is not here:

- **A deploy failed.** The [guide](guide.md#a-deploy-failed) shows how to read the output. When a check stopped the deploy, the message itself says what to change.
- **An app doesn't work.** Start with [its status and its log](guide.md#an-app-doesnt-work).
- **Something else.** Most pages end with a section "If it breaks". [config.md](config.md#the-parts) lists the parts of the system and their pages.

## An alert, or the same text in `just backups`, `just disks` or the system log

The title of an alert starts with the server's name. Search for the rest of the title, or for the text below it.

| The alert says | Go to |
|---|---|
| `drive problems` (a title: the text below it names the problem) | [drive-health.md](drive-health.md#if-it-breaks) |
| `<mount> is <N>% full` | [drive-health.md](drive-health.md#mount-is-n-full) |
| `A USB device disconnected since the last check` | [drive-health.md](drive-health.md#a-usb-device-disconnected-since-the-last-check) |
| `<N> disk errors on <drives> in the kernel log since the last check` | [drive-health.md](drive-health.md#n-disk-errors-on-drives-in-the-kernel-log-since-the-last-check) |
| `<mount> is not mounted` | [drive-health.md](drive-health.md#mount-is-not-mounted) |
| `Repaired <N> damaged files from the backup` | [drive-health.md](drive-health.md#repaired-n-damaged-files-from-the-backup) |
| `<N> damaged files ... need you` | [drive-health.md](drive-health.md#n-damaged-files-are-not-in-the-local-backup-or-changed-since-it-and-need-you) |
| `btrfs on <mount> has recorded errors ... so a scrub started` | [drive-health.md](drive-health.md#btrfs-on-mount-has-recorded-errors--and-the-kernel-log-names-no-damaged-file-so-a-scrub-started) |
| `btrfs on <mount> has recorded errors ... run 'sudo btrfs scrub start -B <mount>'` | [drive-health.md](drive-health.md#run-a-scrub-now) |
| `btrfs on <mount> had recorded errors ...; a scrub read every block and found no damage` | [drive-health.md](drive-health.md#btrfs-on-mount-had-recorded-errors--a-scrub-read-every-block-and-found-no-damage) |
| `btrfs on <mount> has recorded errors again ... since a scrub found it clean` | [drive-health.md](drive-health.md#btrfs-on-mount-has-recorded-errors-again--since-a-scrub-found-it-clean) |
| `btrfs on <mount> has recorded errors ..., and a scrub found <N> it could not fix` | [drive-health.md](drive-health.md#btrfs-on-mount-has-recorded-errors--and-a-scrub-found-n-it-could-not-fix-in-no-file-the-kernel-log-names) |
| `<partition> has recorded <N> filesystem errors` | [drive-health.md](drive-health.md#partition-has-recorded-n-filesystem-errors) |
| `backup stale`: `No run within its limit` | [backups.md](backups.md#no-run-within-its-limit) |
| `the drive holding <repository> is <N>% full` | [backups.md](backups.md#the-drive-holding-repository-is-n-full) |
| `backup failed` | [backups.md](backups.md#if-it-breaks) |
| `backup-check failed` | [backups.md](backups.md#backup-check-failed) |
| `backup failed`, and the job's log ends with exit 3 | [backups.md](backups.md#a-job-ends-with-exit-3) |
| `dump failed`, `ERROR: dump script <name> failed` | [backups.md](backups.md#error-dump-script-name-failed) |
| `connectivity restored` | [network.md](network.md#turn-on-the-connectivity-watchdog) |
| `encrypted folders need attention` | [encryption.md](encryption.md#unlock-after-a-boot) |
| `Scrutiny SMART error (ScrutinyFailure) detected on device` | [drive-health.md](drive-health.md#read-a-drives-smart-counters) |
| Scrutiny shows a failed drive but `smartctl -H` says PASSED | [scrutiny README](../ansible/stacks/scrutiny/README.md#scrutiny-shows-a-failed-drive-but-smartctl--h-says-passed) |
| The same Scrutiny alert every few hours | [scrutiny README](../ansible/stacks/scrutiny/README.md#the-same-alert-arrives-at-every-reading) |
| An alert you expected never came | [alerts.md](alerts.md#an-alert-did-not-arrive) |

## A command stops with a message

| The message | Go to |
|---|---|
| `No tag '<name>' in site.yml` | [deploy.md](deploy.md#no-tag-name-in-siteyml) |
| `argument -t/--tags: expected one argument` | [deploy.md](deploy.md#argument--t--tags-expected-one-argument) |
| `Missing sudo password` | [deploy.md](deploy.md#missing-sudo-password) |
| A task fails on `password_hash` | [deploy.md](deploy.md#a-task-fails-on-password_hash) |
| `Who may open what ...` | [login.md](login.md#decide-who-may-open-an-app) |
| `These secrets still hold a change-me example ...` | [config.md](config.md#edit-a-secret) |
| `Found duplicate mapping key ...` | [login.md](login.md#add-a-user-or-change-a-password) |
| `ntfy_access is {user: {topic: ...}}` | [alerts.md](alerts.md#run-your-own-ntfy-server) |
| `copyparty_folders needs a "*" entry ...` or `app_users names copyparty ...` | [Copyparty README](../ansible/stacks/copyparty/README.md#folders-and-logins) |
| `The drive at ... has no fstype` | [drives.md](drives.md#write-the-drives-list) |
| `<stack> is behind the login, but <service> publishes a port that skips it` | [apps.md](apps.md#stack-is-behind-the-login-but-service-publishes-a-port-that-skips-it) |
| `These stacks run a database and have no dump.sh` | [extending.md](extending.md#dump-a-database) |
| `${...} is a secret: add vault_... to the vault` | [apps.md](apps.md#myapp_-is-a-secret-add-vault_myapp_-to-the-vault) |
| `${...} is not one of the names a compose file can use` | [apps.md](apps.md#-is-not-one-of-the-names-a-compose-file-can-use) |
| `${FAST} is the drive with the role fast, and no entry ... has it` (or `${PRIMARY}`) | [drives.md](drives.md#write-the-drives-list) |
| `... comes from the setting ..._alert_to, which is not set` | [extending.md](extending.md#send-alerts-from-it) |
| `A deploy would ignore these files` | [apps.md](apps.md#a-deploy-would-ignore-these-files) |
| `<stack>: <service> reads .env with env_file`, or `.../.env would do nothing` | [apps.md](apps.md#stack-service-reads-env-with-env_file) |
| `<stack> keeps data in /opt/stacks/...` | [apps.md](apps.md#stack-keeps-data-in-optstacks) |
| `The deploy reads the stacks with docker compose ...` | [deploy.md](deploy.md#the-deploy-reads-the-stacks-with-docker-compose-which-is-not-installed-on-this-computer) |
| `<stack> gets ...localhost, because this host has no private names` | [apps.md](apps.md#stack-gets-localhost-because-this-host-has-no-private-names) |
| `These data directories are outside every path in restic_local_paths` | [backups.md](backups.md#choose-what-is-backed-up) |
| SSH: the host's key changed | [network.md](network.md#ssh-says-the-hosts-key-changed) |
| The encryption scripts: `is not empty`, `A backup is running`, `these differ between` | [encryption.md](encryption.md#if-it-breaks) |
| `tailscale ip -4 did not print one address` | [web-access.md](web-access.md#tailscale-ip--4-did-not-print-one-address) |
| `No zone found with name ...` | [web-access.md](web-access.md#no-zone-found-with-name-examplecom) |
| The deploy fails at `Point each hostname at the tunnel` | [web-access.md](web-access.md#the-deploy-fails-at-point-each-hostname-at-the-tunnel) |
| Caddy does not start: port 443 is in use | [web-access.md](web-access.md#caddy-does-not-start-port-443-is-in-use) |
| `403 RATE_LIMIT_EXCEEDED` from Google Drive | [backups.md](backups.md#403-rate_limit_exceeded-from-google-drive) |
| The cloud backup fails with an auth error | [backups.md](backups.md#the-cloud-backup-fails-with-an-auth-error) |
| Every backup fails after `vault_restic_password` changed | [backups.md](backups.md#every-backup-fails-after-vault_restic_password-changed) |
| `<stack> is behind the login, which needs caddy and tinyauth ...` | [apps.md](apps.md#stack-is-behind-the-login-which-needs-caddy-and-tinyauth-in-stacks-and-a-private_domain) |
| `... has files but ... is empty. Copy the old metadata folder over` | [Garage README](../ansible/stacks/garage/README.md#folder-has-files-but-folder-is-empty) |
| `gitea_sso_enabled needs ...` or `immich_sso_enabled needs ...` | [login.md](login.md#let-an-app-sign-in-through-tinyauth) |
| `immich_sso_enabled and immich_settings need vault_immich_api_key` | [Immich README](../ansible/stacks/immich/README.md#keep-immichs-settings-in-varsyml) |
| `.../system-config answered 401, not 200` | [Immich README](../ansible/stacks/immich/README.md#system-config-answered-401-not-200) |
| `Tinyauth's cookie covers the names under ...` | [login.md](login.md#put-the-login-in-front-of-a-public-name) |
| `... must equal, or be a subdomain of, exactly one domain in cloudflare_zones` | [web-access.md](web-access.md#give-the-host-a-private-domain) |
| `The backup role is on ..., which has no uuid` | [drives.md](drives.md#write-the-drives-list) |
| `backup_local_enabled is true but ... has no drive with the backup role` | [backups.md](backups.md#switch-backups-on) |
| `... is, or holds, ..., which logging in and unlocking need while it is locked` | [encryption.md](encryption.md#keep-an-app-up-while-locked) |

## Something does not open

| What you see | Go to |
|---|---|
| A name does not open, or answers 404 | [web-access.md](web-access.md#a-name-does-not-open-or-answers-404) |
| Every app behind the login fails | [login.md](login.md#the-names-behind-the-login-do-not-open) |
| Tinyauth refuses you an app after you signed in, or a new app is closed to everyone | [login.md](login.md#a-signed-in-user-is-refused-an-app) |
| An app of your own does not start, or its log says `permission denied` | [guide.md](guide.md#an-app-doesnt-work), [apps.md](apps.md#keep-its-data-backed-up) |
| The host does not answer at all | [network.md](network.md#the-host-is-off-the-network) |
| A Pi does not boot after a deploy | [host.md](host.md#a-pi-does-not-boot-after-a-deploy-changed-its-command-line) |
| The unlock page refuses to connect | [encryption.md](encryption.md#the-unlock-page-refuses-to-connect) |
| The `.local` name does not answer | [network.md](network.md#the-local-name-does-not-answer-on-the-direct-link) |
| The unlock page cannot reach the host | [encryption.md](encryption.md#the-unlock-page-cannot-reach-the-host) |
| ntfy restarts with `UNIQUE constraint failed` | [alerts.md](alerts.md#ntfy-restarts-with-failed-to-provision-tokens-unique-constraint-failed) |
| One app misbehaves | its README in [ansible/stacks/](../ansible/stacks/README.md) |

## Drives, memory and data

| What you see | Go to |
|---|---|
| A drive will not mount | [drive-health.md](drive-health.md#a-drive-will-not-mount) |
| Paths on a drive hang, then `No such device` | [drives.md](drives.md#paths-on-a-drive-hang-for-30-seconds-then-fail-with-no-such-device) |
| Every access to a drive is an I/O error | [drives.md](drives.md#every-access-to-a-drive-returns-an-io-error) |
| A drive drops out, or `timing out command` then read-only | [drives.md](drives.md#a-drive-drops-out-or-its-writes-time-out-and-it-turns-read-only) |
| The backup drive `is not a mounted filesystem` | [drives.md](drives.md#a-backup-jobs-log-says-the-backup-drive-is-not-a-mounted-filesystem) |
| An app's folder is empty, or a stack fails on a locked folder | [encryption.md](encryption.md#unlock-after-a-boot) |
| The host is slow or apps are killed | [host.md](host.md#memory-is-running-out) |
| A file, a database, a drive or a host is lost | [recover.md](recover.md) |
