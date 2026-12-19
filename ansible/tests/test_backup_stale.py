#!/usr/bin/env python3
"""backup-stale.py alerts on a job (a profile's backup, or the local check) with no run within its limit, and on one that
never ran, and on nothing else;
--failed names the failed unit's own error, not an older one of another job.

Runs the rendered script (the argument is the folder tests/render.yml rendered into) against status files written here, with a fake alert.sh.
Standard library only.
"""
import datetime
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

work = Path(tempfile.mkdtemp(dir="/tmp"))
status = work / "status.json"
alerts = work / "alerts"
fake_alert = work / "alert.sh"
fake_alert.write_text(f'printf "%s|%s|%s|%s\\n" "$@" >> {alerts}\n')

text = (Path(sys.argv[1]) / "backup/backup-stale.py").read_text()
limits = json.loads(re.search(r"^LIMITS_HOURS = (.*)$", text, re.M).group(1))
assert limits, "the rendered script checks no profile"
text = re.sub(r"^STATUS_FILE = .*$", f"STATUS_FILE = {json.dumps(str(status))}", text, flags=re.M)
text = re.sub(r"^UNLOCKED_JOBS = .*$", "UNLOCKED_JOBS = []", text, flags=re.M)   # asks systemd, which this machine may lack
text = re.sub(r"^ALERT_SH = .*$", f"ALERT_SH = {json.dumps(str(fake_alert))}", text, flags=re.M)
script = work / "backup-stale.py"
script.write_text(text)


def ago(hours, fraction=""):
    """resticprofile's time format: Go's RFC 3339 with up to nine fraction digits and the host's offset."""
    t = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=1))) - datetime.timedelta(hours=hours)
    return t.strftime("%Y-%m-%dT%H:%M:%S") + fraction + "+01:00"


# Every (profile, job) the script checks, with its limit in hours.
jobs = {(p, j): h for p, limit in limits.items() for j, h in limit.items()}


def run(times, *args):
    """Write a status file with a successful run at each {(profile, job): time}, then run the script."""
    profiles = {}
    for (p, j), t in times.items():
        profiles.setdefault(p, {})[j] = {"time": t, "success": True}
    status.write_text(json.dumps({"profiles": profiles}))
    alerts.unlink(missing_ok=True)
    done = subprocess.run([sys.executable, "-I", str(script), *args], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return done.stdout, (alerts.read_text() if alerts.exists() else "")


# Every job ran an hour ago, with nanoseconds as resticprofile writes them: no alert.
_, sent = run({k: ago(1, ".123456789") for k in jobs})
assert sent == "", sent

# The local check past its limit while its backup is on time: one alert, from the system sender, naming only the check.
assert ("local", "check") in jobs, jobs
_, sent = run({k: ago(h + 1 if k == ("local", "check") else 1) for k, h in jobs.items()})
assert sent.startswith("system|backup|backup stale|") and "local check" in sent, sent
assert "local backup" not in sent, sent

# A job that never ran counts as late.
_, sent = run({k: ago(1) for k in jobs if k != ("local", "backup")})
assert sent.startswith("system|backup|backup stale|") and "local backup" in sent, sent

# --status prints each run and sends nothing.
out, sent = run({("local", "backup"): ago(1)}, "--status")
assert "local" in out and "ok" in out and sent == "", (out, sent)

# --failed (backup-alert@.service): one alert that names the unit and restic's first error, the file it could not read,
# not its closing "at least one source file could not be read", nor the older failure of the cloud job.
status.write_text(json.dumps({"profiles": {
    "local": {"backup": {"time": ago(1), "success": False, "stderr":
        '{"message_type":"error","error":{"message":"lstat /data/x: permission denied"}}\n'
        '{"message_type":"exit_error","code":3,"message":"Warning: at least one source file could not be read"}\n'}},
    "cloud-1": {"backup": {"time": ago(48), "success": False, "stderr": "googleapi: Error 500"}}}}))
alerts.unlink(missing_ok=True)
subprocess.run([sys.executable, "-I", str(script), "--failed", "backup-local"], check=True, timeout=30)
sent = alerts.read_text()
assert sent.startswith("system|backup|backup failed|") and "backup-local" in sent and "lstat /data/x" in sent, sent
assert "Error 500" not in sent, sent

print("backup-stale.py: all cases passed")
