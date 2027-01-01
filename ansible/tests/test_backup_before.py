#!/usr/bin/env python3
"""backup-before.sh stops a backup when the backup drive, a data drive or an encrypted folder is not mounted, and runs the dumps.

A backup that ran anyway would save a snapshot of an empty folder, and enough of those push the good snapshots out. The
mistakes this catches: the check inverted or its exit dropped, a drive or the encrypted folder left out of the list, and
the trailing /. dropped from the mountpoint call (the placeholder of a missing automount drive is a mount point too).
A dump that fails must not stop the backup or cost an older dump, and must alert. Pruning one stack's dumps must not touch those of
a stack whose name starts the same.

Runs the rendered script (the argument is the folder tests/render.yml rendered into) beside fake stacks and a fake alert.sh, with a
fake mountpoint and df. Standard library only.
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# What tests/render.yml gives render-full: the backup drive, the two data drives and the encrypted folder.
required = ["/mnt/backup", "/mnt/fast", "/mnt/primary", "/mnt/primary/immich"]

work = Path(tempfile.mkdtemp(dir="/tmp"))
bin_dir = work / "bin"
bin_dir.mkdir()
dumps, sent = work / "dumps", work / "sent"
scripts = work / "scripts"
for folder in ("scripts", "app", "app-two", "broken"):
    (work / folder).mkdir()


def tool(name, body, folder=bin_dir):
    (folder / name).write_text("#!/bin/bash\n" + body)
    (folder / name).chmod(0o755)


# mountpoint -q <path>/. succeeds for each path in "mounted"; a bare path always succeeds, as an automount placeholder does.
tool("mountpoint", f'[[ "$2" == */. ]] || exit 0\ngrep -qxF "${{2%/.}}" {work}/mounted\n')
tool("df", 'echo Use%; echo " 50%"\n')
tool("alert.sh", f'echo "$*" >> {sent}\n', scripts)
for name in ("app", "app-two"):
    tool("dump.sh", f'echo new > "$1/{name}-20260105.sql"\n', work / name)
tool("dump.sh", 'touch "$1/broken-20260105.sql.tmp"; exit 1\n', work / "broken")

script, n = re.subn(r"(?m)^dump_dir=.*$", f"dump_dir={dumps}", (Path(sys.argv[1]) / "backup/backup-before.sh").read_text())
assert n == 1, "the script sets dump_dir once"
(scripts / "backup-before.sh").write_text(script)


def run(mounted):
    shutil.rmtree(dumps, ignore_errors=True)
    for stack in ("app", "app-two", "broken"):
        (dumps / stack).mkdir(parents=True)
        for day in range(1, 5):
            (dumps / stack / f"{stack}-2026010{day}.sql").touch()
    sent.unlink(missing_ok=True)
    (work / "mounted").write_text("".join(f"{path}\n" for path in mounted))
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin"}
    return subprocess.run(["bash", str(scripts / "backup-before.sh"), "local"], env=env, capture_output=True, text=True)


done = run(required)
assert done.returncode == 0, (done.returncode, done.stderr)   # though one dump failed
kept = {folder.name: sorted(path.name for path in folder.iterdir()) for folder in dumps.iterdir()}
for name in ("app", "app-two"):
    assert kept[name] == [f"{name}-20260103.sql", f"{name}-20260104.sql", f"{name}-20260105.sql"], kept
assert kept["broken"] == [f"broken-2026010{day}.sql" for day in range(1, 5)], ("a failed dump keeps every older one", kept)
alerts = sent.read_text().splitlines()
assert len(alerts) == 1 and "dump script broken failed" in alerts[0], alerts

for missing in required:
    done = run([path for path in required if path != missing])
    assert done.returncode != 0, f"a backup ran with {missing} not mounted"
    assert f"ERROR: {missing} is not a mounted filesystem" in done.stderr, done.stderr
    assert not (dumps / "app/app-20260105.sql").exists(), f"the dumps ran with {missing} not mounted"

print("backup-before.sh: all cases passed")
