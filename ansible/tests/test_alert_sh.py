#!/usr/bin/env python3
"""alert.sh logs every alert and sends it only to the destination its sender names.

Runs the shipped script beside the alert.conf tests/render.yml rendered (into the folder in the argument): one with destinations,
one with none. curl and logger are fakes. Standard library only.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

work = Path(tempfile.mkdtemp(dir="/tmp"))
bin_dir = work / "bin"
bin_dir.mkdir()
curl_log = work / "curl"
logger_log = work / "logger"

# curl records its arguments on one line; FAKE_CURL_FAIL=1 makes it fail as a refused alert does.
(bin_dir / "curl").write_text(f'#!/bin/bash\necho "$*" >> {curl_log}\n[ -z "$FAKE_CURL_FAIL" ]\n')
(bin_dir / "curl").chmod(0o755)
(bin_dir / "logger").write_text(f'#!/bin/bash\nprintf "%s|%s\\n" "$2" "$3" >> {logger_log}\n')
(bin_dir / "logger").chmod(0o755)


def script(conf, folder):
    (work / folder).mkdir()
    shutil.copy(conf, work / folder / "alert.conf")
    return Path(shutil.copy(Path(__file__).resolve().parent.parent / "roles/base/files/alert.sh", work / folder))


def run(path, sender, fail=""):
    curl_log.unlink(missing_ok=True)
    logger_log.unlink(missing_ok=True)
    done = subprocess.run(["bash", str(path), sender, "backup", "backup failed", "disk full"], capture_output=True, text=True, timeout=30,
                          env={"PATH": f"{bin_dir}:/usr/bin:/bin", "FAKE_CURL_FAIL": fail})
    assert done.returncode == 0, done   # an alert never fails its caller
    return (curl_log.read_text() if curl_log.exists() else ""), logger_log.read_text()


rendered = Path(sys.argv[1]) / "sso-off"
on = script(rendered / "own-alert.conf", "on")
off = script(rendered / "own-alert-off.conf", "off")

# Each sender sends to its own destination, with its own token or none, and every alert is logged.
curl, logged = run(on, "unlock")
assert logged == "backup|disk full\n" and "Title: render-full: backup failed" in curl and "--data-raw disk full" in curl, (curl, logged)
assert "https://ntfy.sh/unlock-topic" in curl and "Authorization: Bearer tk_unlock" in curl, curl
curl, _ = run(on, "system")
assert "https://ntfy.sh/host-topic" in curl and "Authorization" not in curl, curl

# A refused alert is written to the system log beside it.
_, logged = run(on, "system", fail="1")
assert "backup|disk full\n" in logged and "the alert could not be sent to ntfy" in logged, logged

# A sender that names no destination only writes to the log.
curl, logged = run(off, "system")
assert curl == "" and logged == "backup|disk full\n", (curl, logged)

print("alert.sh: each sender sends to its own destination with its own token; none sends only to the log")
