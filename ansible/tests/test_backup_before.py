#!/usr/bin/env python3
"""backup-before.sh stops a backup when the backup drive, a data drive or an encrypted folder is not mounted.

A backup that ran anyway would save a snapshot of an empty folder, and enough of those push the good snapshots out. The
mistakes this catches: the check inverted or its exit dropped, a drive or the encrypted folder left out of the list, and
the trailing /. dropped from the mountpoint call (the placeholder of a missing automount drive is a mount point too).

Runs the rendered script (the argument is the folder tests/render.yml rendered into) with a fake mountpoint and df, and
a fake backup-stacks.sh that records that the dumps ran. Standard library only.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# What tests/render.yml gives render-full: the backup drive, the two data drives and the encrypted folder.
required = ["/mnt/backup", "/mnt/fast", "/mnt/primary", "/mnt/primary/immich"]

work = Path(tempfile.mkdtemp(dir="/tmp"))
bin_dir = work / "bin"
bin_dir.mkdir()
dumped = work / "dumped"


def tool(name, body):
    (bin_dir / name).write_text("#!/bin/bash\n" + body)
    (bin_dir / name).chmod(0o755)


# mountpoint -q <path>/. succeeds for each path in "mounted"; a bare path always succeeds, as an automount placeholder does.
tool("mountpoint", f'[[ "$2" == */. ]] || exit 0\ngrep -qxF "${{2%/.}}" {work}/mounted\n')
tool("df", 'echo Use%; echo " 50%"\n')
tool("backup-stacks.sh", f"touch {dumped}\n")

script, n = re.subn(r"(?m)^bash \S+/backup-stacks\.sh'?$", f"bash {bin_dir}/backup-stacks.sh", (Path(sys.argv[1]) / "backup/backup-before.sh").read_text())
assert n == 1, "the script ends by running backup-stacks.sh"
(work / "backup-before.sh").write_text(script)


def run(mounted):
    dumped.unlink(missing_ok=True)
    (work / "mounted").write_text("".join(f"{path}\n" for path in mounted))
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin"}
    return subprocess.run(["bash", str(work / "backup-before.sh"), "local"], env=env, capture_output=True, text=True)


done = run(required)
assert done.returncode == 0 and dumped.exists(), (done.returncode, done.stderr)

for missing in required:
    done = run([path for path in required if path != missing])
    assert done.returncode != 0, f"a backup ran with {missing} not mounted"
    assert f"ERROR: {missing} is not a mounted filesystem" in done.stderr, done.stderr
    assert not dumped.exists(), f"the dumps ran with {missing} not mounted"

print("backup-before.sh: all cases passed")
