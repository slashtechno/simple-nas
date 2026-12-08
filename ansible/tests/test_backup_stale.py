#!/usr/bin/env python3
"""backup-stale.py alerts on a profile with no backup within its limit, and on one that never ran, and on nothing else.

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
text = text.replace(re.search(r'"/bin/bash", ("[^"]*alert\.sh")', text).group(1), json.dumps(str(fake_alert)))
script = work / "backup-stale.py"
script.write_text(text)


def ago(hours, fraction=""):
    """resticprofile's time format: Go's RFC 3339 with up to nine fraction digits and the host's offset."""
    t = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=1))) - datetime.timedelta(hours=hours)
    return t.strftime("%Y-%m-%dT%H:%M:%S") + fraction + "+01:00"


def run(times, *args):
    status.write_text(json.dumps({"profiles": {p: {"backup": {"time": t, "success": True}} for p, t in times.items()}}))
    alerts.unlink(missing_ok=True)
    done = subprocess.run([sys.executable, "-I", str(script), *args], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return done.stdout, (alerts.read_text() if alerts.exists() else "")


# Every profile backed up an hour ago, with nanoseconds as resticprofile writes them: no alert.
_, sent = run({p: ago(1, ".123456789") for p in limits})
assert sent == "", sent

# One profile past its limit: one alert, from the system sender, naming only that profile.
late = next(iter(limits))
_, sent = run({p: ago(limits[p] + 1 if p == late else 1) for p in limits})
assert sent.startswith("system|backup|backup stale|") and late in sent, sent
assert all(p not in sent for p in limits if p != late), sent

# A profile that never ran counts as late.
_, sent = run({p: ago(1) for p in list(limits)[1:]})
assert f"{late} (last run: never)" in sent, sent

# --status prints each run and sends nothing.
out, sent = run({late: ago(1)}, "--status")
assert late in out and "ok" in out and sent == "", (out, sent)

print("backup-stale.py: all cases passed")
