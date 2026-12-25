> **Status: active plan. The code is ready; the steps on the hosts are not done yet. Delete this file when they are.**

# Clean up the hosts after the leftovers were removed

1. On the host that runs `gitea-runner`, before the deploy. Otherwise the runner registers again, and its old entry stays in Gitea:

   ```bash
   docker stop gitea-runner
   sudo mv /mnt/fast/appdata/gitea/runner /mnt/fast/appdata/gitea-runner   # its registration
   ```

2. Deploy every host from the laptop: `just deploy`.
3. On each host, delete the files that nothing reads any more:

   ```bash
   sudo rm -f /opt/stacks/scripts/restore-stacks.sh /opt/stacks/backups/.dockerignore
   sudo rm -f /mnt/fast/appdata/copyparty/config/{copyparty,extra,rclone}.conf   # they are in /opt/stacks/copyparty
   ```
