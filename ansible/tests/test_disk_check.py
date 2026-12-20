#!/usr/bin/env python3
"""disk-check.sh: alerts on filesystem and disk errors, repairs damaged btrfs files from the backup, and is quiet otherwise.

Runs the script with a fake /sys/fs/ext4, kernel log, alert.sh (records its arguments), findmnt, btrfs (error counters
in a file, the scrub's status in another), systemd-run (runs the command), resticprofile (restores from a folder) and
gocryptfs-xray (answers per socket and encrypted name). A damaged file is one that cannot be read. Standard library only.
"""
import os
import re
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

template = Path(__file__).resolve().parent.parent / "roles/base/templates/disk-check.sh.j2"   # disk-check.sh.j2: its five settings are replaced below
work = Path(tempfile.mkdtemp(dir="/tmp")).resolve()
bin_dir, mnt, backup, sent, counters = work / "bin", work / "mnt", work / "backup", work / "sent", work / "counters"
scrub, scrubs, state = work / "scrub", work / "scrubs", work / "state"   # the scrub's status, each scrub started, the check's state
state.mkdir()
bin_dir.mkdir()
sockets = work / "s"   # short: macOS allows 104 bytes in a socket path
log = work / "kernel.log"
profiles = work / "profiles.yaml"


# The template's five settings, pointed at the fakes; the rest of it is plain bash.
settings = {"alert": str(bin_dir / "alert.sh"), "profiles": str(profiles), "ctlsock_dir": str(sockets), "full_percent": "90",
            "mounts": f"({mnt})"}
source = template.read_text()
for name, value in settings.items():
    source, n = re.subn(rf"^{name}=.*$", lambda _, line=f"{name}={value}": line, source, flags=re.M)
    assert n == 1, f"{name}= appears once in the template"
source = source.replace("{% raw %}\n", "").replace("{% endraw %}\n", "")
assert "{{" not in source and "{%" not in source, "the template has Jinja beyond its five settings"
script = work / "disk-check.sh"
script.write_text(source)


def tool(name, body):
    (bin_dir / name).write_text("#!/bin/bash\n" + body)
    (bin_dir / name).chmod(0o755)


tool("alert.sh", f'printf "%s|%s|%s|%s\\n" "$1" "$2" "$3" "$4" >> {sent}\n')
# Every file is on the one btrfs drive, /dev/sda1; another device has no mount, as with the real findmnt.
tool("findmnt", f'while [ $# -gt 0 ]; do [ "$1" = -S ] && [ "$2" != /dev/sda1 ] && exit 1; shift; done\necho {mnt}\n')
tool("btrfs", f'''case "$1 $2" in
  "device stats") if [ "$3" = -z ]; then echo 0 > {counters}; exit 0; fi
                  n=$(cat {counters}); echo "[/dev/sda1].corruption_errs $n"; echo "[/dev/sda1].read_io_errs 0"
                  [ "$n" = 0 ] || exit 64 ;;
  "inspect-internal inode-resolve") [ "$3" = 257 ] && echo {mnt}/photos/b.jpg ;;
  "scrub status") cat {scrub} 2> /dev/null ;;
  "scrub start") echo "$@" >> {scrubs} ;;
esac
''')
# gocryptfs-xray -decrypt-paths SOCKET, the encrypted name on stdin. Two folders encrypt the same name to different files,
# so asking the wrong folder's socket gives a wrong name.
tool("gocryptfs-xray", f'''read -r name
case "$2|$name" in
  "{sockets}{mnt}/vault.sock|Xk2/Qa9") echo reports/2026.pdf ;;
  "{sockets}{mnt}/notes.sock|Xk2/Qa9") echo wrong.txt ;;
  *) exit 1 ;;
esac
''')
# resticprofile -c P local.restore latest --no-cache --include F --target T --verify
tool("systemd-run", 'while [ "$1" != btrfs ]; do shift; done; "$@"\n')
tool("resticprofile", f'[ -f "{backup}$7" ] || exit 0; mkdir -p "$(dirname "$9$7")"; cp -p "{backup}$7" "$9$7"\n')


def damaged(path, backed_up, changed_since=False):
    """A file that cannot be read. Its backup copy (restic keeps the modification time) has the same size and time,
    unless the file was changed after the backup."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("rotten-edited" if changed_since else "rotten")
    if backed_up:
        copy = Path(str(backup) + str(path))
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_text("good!!")
        os.utime(path, (1_700_000_000 + (3600 if changed_since else 0),) * 2)
        os.utime(copy, (1_700_000_000,) * 2)
    path.chmod(0o000)


def run(kernel_log, ext4=None, btrfs_errors=0, has_backup=True, status=False, used=50):
    for p in (sent, work / "sys"):
        shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
    for device, count in (ext4 or {}).items():
        (work / "sys" / device).mkdir(parents=True)
        (work / "sys" / device / "errors_count").write_text(f"{count}\n")
    counters.write_text(f"{btrfs_errors}\n")
    log.write_text(kernel_log)
    tool("df", f'echo Use%; echo " {used}%"\n')
    profiles.write_text("") if has_backup else profiles.unlink(missing_ok=True)
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "DISK_CHECK_SYS": str(work / "sys"), "DISK_CHECK_LOG": f"cat {log}",
           "DISK_CHECK_BTRFS_MOUNTS": str(mnt), "DISK_CHECK_STATE": str(state)}
    args = ["bash", str(script)] + (["--status"] if status else [])
    result = subprocess.run(args, env=env, capture_output=True, text=True)
    alerts = sent.read_text().splitlines() if sent.exists() else []
    return result.returncode, alerts, result.stdout


code, alerts, _ = run("usb 2-1: new SuperSpeed USB device\n", ext4={"sda1": 0})
assert code == 0 and alerts == [], (code, alerts)

# A drive at the threshold alerts; one below it does not (the first case above is at 50%).
code, alerts, _ = run("", used=90)
assert code == 1 and f"{mnt} is 90% full" in alerts[0] and "|drive problems|" in alerts[0], alerts

code, alerts, _ = run("", ext4={"sda1": 3})
assert code == 1 and len(alerts) == 1 and "sda1 has recorded 3 filesystem errors" in alerts[0], alerts
assert alerts[0].split("|")[:2] == ["system", "drives"], alerts

code, alerts, _ = run("blk_update_request: I/O error, dev sda, sector 42\nBuffer I/O error on dev sda1\n")
assert code == 1 and "2 disk errors" in alerts[0] and "sector 42" in alerts[0], alerts

# The drive vanished (here: switched off) and the writes in flight failed: the alert names the disconnect as the likely cause.
code, alerts, _ = run("usb 2-1: USB disconnect, device number 2\ndevice offline error, dev sdb, sector 0\n"
                      "Buffer I/O error on dev sdb1, logical block 7, lost sync page write\n")
assert code == 1 and "disconnected" in alerts[0] and "1 disk errors followed" in alerts[0], alerts

code, alerts, _ = run("BTRFS warning (device sda1): space cache v1 is being deprecated\n")   # harmless
assert code == 0 and alerts == [], alerts

# A scrub found a.jpg (a block the drive cannot read) and new.pdf (a failed checksum), a read found inode 257 (b.jpg).
# a.jpg and b.jpg are in the backup; new.pdf is not.
damaged(mnt / "photos" / "a.jpg", backed_up=True)
damaged(mnt / "photos" / "b.jpg", backed_up=True)
damaged(mnt / "new.pdf", backed_up=False)
scrub_log = ("BTRFS warning (device sda1 state EA): i/o error at logical 1 on dev /dev/sda1, physical 2, root 5, inode 300, "
             "offset 0, length 4096, links 1 (path: photos/a.jpg)\n"
             "BTRFS warning (device sda1): checksum error at logical 9 on dev /dev/sda1, physical 9, root 5, inode 301, "
             "offset 0, length 4096, links 1 (path: new.pdf)\n"
             "BTRFS warning (device sda1): csum failed root 5 ino 257 off 0 csum 0x1 expected csum 0x2 mirror 1\n")

code, alerts, out = run(scrub_log, btrfs_errors=3, status=True)   # --status: report, change nothing
assert code == 0 and alerts == [] and "corruption_errs 3" in out and "photos/a.jpg" in out and "new.pdf" in out, out
assert (mnt / "photos" / "a.jpg").stat().st_mode & 0o777 == 0, "status mode repaired a file"

code, alerts, _ = run(scrub_log, btrfs_errors=3, has_backup=False)   # no backup on this host: nothing to repair from
assert code == 1 and "3 damaged files are not in the local backup" in alerts[0], alerts

code, alerts, _ = run(scrub_log, btrfs_errors=3)
assert code == 1 and len(alerts) == 1, alerts
assert "Repaired 2 damaged files" in alerts[0] and "1 damaged files are not in the local backup" in alerts[0], alerts
assert (mnt / "photos" / "a.jpg").read_text() == "good!!" and (mnt / "photos" / "b.jpg").read_text() == "good!!"
assert not (mnt / ".disk-check-restore").exists()
assert counters.read_text().strip() == "3", "counters cleared while new.pdf is still damaged"

# The kernel log names a file once; it is still reported, and no scrub starts, until someone deals with it.
code, alerts, out = run("", btrfs_errors=3)
assert code == 1 and "1 damaged files are not in the local backup" in alerts[0] and not scrubs.exists(), alerts
_, _, out = run("", btrfs_errors=3, status=True)
assert "new.pdf" in out, out

(mnt / "new.pdf").chmod(0o644)
(mnt / "new.pdf").unlink()   # the owner restored or deleted it by hand
# A count, and no damaged file named: one scrub starts, and none while it runs.
scrub.write_text("Scrub started:    Thu Dec 10 22:01:15 2026\nStatus:           finished\n\tcsum_errors: 0\n")
code, alerts, _ = run(scrub_log, btrfs_errors=3)
assert code == 1 and "no damaged file" in alerts[0] and scrubs.read_text().count("start") == 1, alerts
scrub.write_text("Scrub started:    Sat Dec 19 06:00:00 2026\nStatus:           running\n")
code, alerts, _ = run(scrub_log, btrfs_errors=3)
assert code == 0 and alerts == [] and scrubs.read_text().count("start") == 1, alerts

# It found errors it names no file for: they need the owner, and no second scrub starts.
scrub.write_text("Scrub started:    Sat Dec 19 06:00:00 2026\nStatus:           finished\n"
                 "\tcsum_errors: 2\n\tuncorrectable_errors: 2\n\tcorrected_errors: 0\n")
code, alerts, _ = run(scrub_log, btrfs_errors=3)
assert code == 1 and "found 2" in alerts[0] and scrubs.read_text().count("start") == 1 and counters.read_text().strip() == "3"

# It read every block and fixed what it found (a second copy of the metadata): no damage is left, so the count is cleared.
scrub.write_text("Scrub started:    Sat Dec 19 06:00:00 2026\nStatus:           finished\n"
                 "\tcsum_errors: 1\n\tuncorrectable_errors: 0\n\tcorrected_errors: 1\n")
code, alerts, _ = run(scrub_log, btrfs_errors=3)
assert code == 1 and counters.read_text().strip() == "0" and scrubs.read_text().count("start") == 1, alerts

# The count comes back after that clean scrub (a flaky cable): the owner hears of it, and no second scrub starts.
code, alerts, _ = run("", btrfs_errors=1)
assert code == 1 and "cable" in alerts[0] and scrubs.read_text().count("start") == 1, alerts

damaged(mnt / "photos" / "a.jpg", backed_up=True)
code, alerts, _ = run(scrub_log, btrfs_errors=1)   # every damaged file repaired: the counters are cleared
assert "Repaired 1 damaged files" in alerts[0] and "no damaged file" not in alerts[0], alerts
assert counters.read_text().strip() == "0"

# A file changed after the last backup (a live database, an edited document) is never swapped for the older copy.
damaged(mnt / "photos" / "a.jpg", backed_up=True, changed_since=True)
code, alerts, _ = run(scrub_log, btrfs_errors=1)
assert "Repaired" not in alerts[0] and "1 damaged files are not in the local backup, or changed since it" in alerts[0], alerts
(mnt / "photos" / "a.jpg").chmod(0o644)
assert (mnt / "photos" / "a.jpg").read_text() == "rotten-edited"

# A damaged file inside an encrypted folder: the scrub names its encrypted file. Unlocked (the folder's control socket is
# there), it is restored under its readable name; locked, it is left for the owner under its encrypted name.
damaged(mnt / ".vault.gocryptfs" / "Xk2" / "Qa9", backed_up=False)
damaged(mnt / "vault" / "reports" / "2026.pdf", backed_up=True)
vault_log = ("BTRFS warning (device sda1): checksum error at logical 5 on dev /dev/sda1, physical 5, root 5, inode 400, "
             "offset 0, length 4096, links 1 (path: .vault.gocryptfs/Xk2/Qa9)\n")
listeners = []
for folder in ("vault", "notes"):
    path = Path(f"{sockets}{mnt}/{folder}.sock")
    path.parent.mkdir(parents=True, exist_ok=True)
    listeners.append(socket.socket(socket.AF_UNIX))
    listeners[-1].bind(str(path))
code, alerts, _ = run(vault_log, btrfs_errors=1)
assert f"Repaired 1 damaged files from the backup: {mnt}/vault/reports/2026.pdf" in alerts[0], alerts
assert (mnt / "vault" / "reports" / "2026.pdf").read_text() == "good!!" and not (mnt / "notes" / "wrong.txt").exists()

# Not in the backup: reported under its readable name, but the list the check keeps names only the encrypted file.
Path(str(backup) + str(mnt / "vault" / "reports" / "2026.pdf")).unlink()
damaged(mnt / "vault" / "reports" / "2026.pdf", backed_up=False)
code, alerts, _ = run(vault_log, btrfs_errors=1)
assert f"{mnt}/vault/reports/2026.pdf" in alerts[0], alerts
assert "2026.pdf" not in (state / "damaged").read_text() and "Qa9" in (state / "damaged").read_text()
(mnt / "vault" / "reports" / "2026.pdf").chmod(0o644)

damaged(mnt / "vault" / "reports" / "2026.pdf", backed_up=True)
for listener in listeners:
    listener.close()
shutil.rmtree(sockets)   # locked: no sockets
code, alerts, _ = run(vault_log, btrfs_errors=1)
assert "Repaired" not in alerts[0] and f"need you: {mnt}/.vault.gocryptfs/Xk2/Qa9" in alerts[0], alerts
assert (mnt / "vault" / "reports" / "2026.pdf").stat().st_mode & 0o777 == 0, "a locked folder's file was written"

for path in (mnt / ".vault.gocryptfs" / "Xk2" / "Qa9", mnt / "vault" / "reports" / "2026.pdf"):
    path.chmod(0o644)   # so rmtree can remove them
shutil.rmtree(work)
print("disk-check.sh: all cases passed")
