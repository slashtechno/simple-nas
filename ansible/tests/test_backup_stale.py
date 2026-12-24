#!/usr/bin/env python3
"""backup-stale.sh alerts on a backup job with no good run within its limit, and on one that never ran, and on nothing else.

Runs the rendered script (the argument is the folder tests/render.yml rendered into) beside a fake alert.sh, with a folder of
stamps made here and a fake systemctl. Standard library only.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

work = Path(tempfile.mkdtemp(dir="/tmp"))
bin_dir, stamps, sent = work / "bin", work / "stamps", work / "sent"
bin_dir.mkdir()
script = Path(shutil.copy(Path(sys.argv[1]) / "backup/backup-stale.sh", work))
for path, body in {work / "alert.sh": f'printf "%s|%s|%s|%s\\n" "$@" >> {sent}', bin_dir / "systemctl": '[ "$1" != is-failed ]'}.items():
    path.write_text(f"#!/bin/bash\n{body}\n")
    path.chmod(0o755)

limits = {job: int(hours) for job, hours in re.findall(r"^check (\S+) (\d+)$", script.read_text(), re.M)}
assert set(limits) == {"backup-local", "backup-check", "backup-cloud"}, limits


def run(hours_ago, *args):
    """Make a stamp that many hours old for each job named, then run the script."""
    shutil.rmtree(stamps, ignore_errors=True)
    stamps.mkdir()
    sent.unlink(missing_ok=True)
    for job, hours in hours_ago.items():
        (stamps / job).touch()
        os.utime(stamps / job, (time.time() - hours * 3600,) * 2)
    done = subprocess.run(["bash", str(script), *args], capture_output=True, text=True, timeout=30,
                          env={"PATH": f"{bin_dir}:/usr/bin:/bin", "BACKUP_STAMPS": str(stamps)})
    assert done.returncode == 0, done
    return done.stdout, (sent.read_text() if sent.exists() else "")


# Every job just inside its limit: no alert.
_, alert = run({job: hours - 1 for job, hours in limits.items()})
assert alert == "", alert

# The check past its limit, the backups on time: one alert, naming only the check.
_, alert = run({job: hours + 1 if job == "backup-check" else 1 for job, hours in limits.items()})
assert alert.startswith("system|backup|backup stale|") and "backup-check" in alert and "backup-local" not in alert, alert

# A job that never ran counts as late; --status prints it and sends nothing.
fresh = {job: 1 for job in limits if job != "backup-local"}
_, alert = run(fresh)
assert "backup-local: last good run never" in alert and "backup-cloud" not in alert, alert
out, alert = run(fresh, "--status")
assert alert == "" and out.count("LATE") == 1 and len(out.splitlines()) == len(limits), (out, alert)

print("backup-stale.sh: all cases passed")
