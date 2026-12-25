#!/usr/bin/env python3
"""unlock.sh --alert sends one alert naming the locked folders, and nothing when none is locked.

Runs the shipped script from a temporary folder, beside a fake alert.sh (records its arguments), a fake after-unlock.d and a
list of encrypted folders, with a fake mountpoint. Standard library only.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

work = Path(tempfile.mkdtemp(dir="/tmp"))
bin_dir = work / "bin"
bin_dir.mkdir()
sent = work / "sent"

# mountpoint -q <path>/. succeeds for every path listed in "unlocked" (one path per line).
(bin_dir / "mountpoint").write_text('#!/bin/bash\npath="${2%/.}"\ngrep -qxF "$path" "$FAKE/unlocked"\n')
(bin_dir / "mountpoint").chmod(0o755)
# The host's scripts folder. The fake alert.sh records "message|tag|title|sender" for each call.
scripts = work / "scripts"
(scripts / "after-unlock.d").mkdir(parents=True)
shutil.copy(Path(__file__).resolve().parent.parent / "roles/encryption/files/unlock.sh", scripts)
for name, body in {"alert.sh": f'printf "%s|%s|%s|%s\\n" "$4" "$2" "$3" "$1" >> {sent}',
                   "after-unlock.d/00-containers.sh": f"echo started >> {work}/started; rm -f {scripts}/.stopped-for-lock"}.items():
    (scripts / name).write_text(f"#!/bin/bash\n{body}\n")
    (scripts / name).chmod(0o755)

# The folders, and where each one's encrypted files are. One path has a space.
ciphers = {f"{work}/photos": work / ".photos.gocryptfs", f"{work}/my files": work / ".my files.gocryptfs"}
mounts = list(ciphers)
(scripts / "encrypted-folders").write_text("".join(f"{m}\n" for m in mounts))


def run(unlocked, missing=(), *args):
    sent.unlink(missing_ok=True)
    for mount, path in ciphers.items():   # a folder whose drive is not mounted has no ciphertext folder
        path.mkdir(exist_ok=True)
        if mount in missing:
            path.rmdir()
    (work / "unlocked").write_text("".join(f"{m}\n" for m in unlocked))
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "FAKE": str(work)}
    done = subprocess.run(["bash", str(scripts / "unlock.sh"), *(args or ["--alert"])], env=env, input="pass\n",
                          capture_output=True, text=True, timeout=30)
    return done, (sent.read_text() if sent.exists() else "")


done, text = run(mounts)
assert done.returncode == 0 and text == "", ("everything unlocked sends nothing", done, text)
assert done.stdout == "", "--alert prints nothing of its own"

# Each folder locked in turn, the others unlocked: only that one is named.
for locked in mounts:
    done, text = run([m for m in mounts if m != locked])
    assert done.returncode == 0 and text.count("\n") == 1, (done, text)
    message, tag, title, sender = text.rstrip("\n").split("|")
    assert locked in message and all(m not in message for m in mounts if m != locked), message
    assert "Locked, waiting for the passphrase" in message and "nlock" in message, message
    assert sender == "unlock" and tag == "unlock" and "attention" in title, (sender, tag, title)

done, text = run([])
assert all(m in text for m in mounts), text

# A folder with no ciphertext (its drive did not mount) alerts too, apart from the locked ones, and the others stay out of it.
for gone in mounts:
    done, text = run([m for m in mounts if m != gone], missing=[gone])
    assert done.returncode == 0 and text.count("\n") == 1, (done, text)
    message = text.split("|")[0]
    assert "No encrypted files found" in message and gone in message and "Locked, waiting" not in message, message
    assert all(m not in message for m in mounts if m != gone), message

# A plain unlock after a lock: the containers the lock stopped start only when every folder is unlocked.
stopped = scripts / ".stopped-for-lock"
started = work / "started"
stopped.write_text("app\n")
done, _ = run([], (), "")          # nothing unlocks (the folders' paths do not exist here): they stay stopped
assert done.returncode != 0 and not started.exists() and stopped.exists(), done
done, _ = run(mounts, (), "")      # everything already unlocked, as after a lock that failed on a busy folder: they start
assert done.returncode == 0 and started.exists() and not stopped.exists(), done

# The unlock page's address, which unlock-alert.service passes, replaces the command in the message.
done, text = run([], (), "--alert", "Unlock at https://unlock-page.example.com")
assert "Unlock at https://unlock-page.example.com" in text and "unlock.sh" not in text, text

# No list of folders (a deploy that stopped half way) is an error, never "Already unlocked".
(scripts / "encrypted-folders").write_text("")
done, _ = run(mounts, (), "")
assert done.returncode == 1 and "missing or empty" in done.stderr, done

print("unlock.sh --alert: one alert naming the locked folders, none when everything is unlocked")
