#!/usr/bin/env python3
"""disk-check.sh sends one alert when a filesystem recorded errors or the kernel logged disk errors, and none otherwise.

Runs the script with a fake /sys/fs/ext4, kernel log and alert.sh, which records its arguments. Standard library only.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

script = Path(sys.argv[1])
work = Path(tempfile.mkdtemp(dir="/tmp"))
sent = work / "sent"
alert = work / "alert.sh"
alert.write_text(f'#!/bin/bash\nprintf "%s|%s|%s|%s\\n" "$1" "$2" "$3" "$4" >> {sent}\n')
alert.chmod(0o755)
log = work / "kernel.log"
# A fake `btrfs device stats --check`: /mnt/bad has 2 checksum errors (exit 64), any other mount none.
fake_btrfs = work / "btrfs"
fake_btrfs.write_text('#!/bin/bash\nif [ "$4" = /mnt/bad ]; then printf "[/dev/sda1].corruption_errs 2\\n[/dev/sda1].read_io_errs 0\\n"; exit 64; fi\n'
                      'printf "[/dev/sdb1].corruption_errs 0\\n"\n')
fake_btrfs.chmod(0o755)


def run(counts, kernel_log, btrfs_mounts=""):
    sys_dir = work / "sys"
    subprocess.run(["rm", "-rf", str(sys_dir), str(sent)], check=True)
    for device, count in counts.items():
        (sys_dir / device).mkdir(parents=True)
        (sys_dir / device / "errors_count").write_text(f"{count}\n")
    log.write_text(kernel_log)
    env = {"PATH": f"{work}:/usr/bin:/bin", "DISK_CHECK_SYS": str(sys_dir), "DISK_CHECK_LOG": f"cat {log}",
           "DISK_CHECK_BTRFS_MOUNTS": btrfs_mounts}
    result = subprocess.run(["bash", str(script), str(alert)], env=env, capture_output=True, text=True)
    return result.returncode, sent.read_text().splitlines() if sent.exists() else []


code, alerts = run({"sda1": 0, "mmcblk0p2": 0}, "usb 2-1: new SuperSpeed USB device\n")
assert code == 0 and alerts == [], (code, alerts)

code, alerts = run({"sda1": 3, "sdb1": 0}, "")
assert code == 1 and len(alerts) == 1, (code, alerts)
sender, tag, title, message = alerts[0].split("|")
assert (sender, tag) == ("system", "drives") and "sda1 has recorded 3 filesystem errors" in message, alerts

code, alerts = run({"sda1": 0}, "x\nblk_update_request: I/O error, dev sda, sector 42\nBuffer I/O error on dev sda1\n")
assert code == 1 and len(alerts) == 1 and "2 disk errors" in alerts[0] and "sector 42" in alerts[0], alerts

code, alerts = run({}, "", "/mnt/good")
assert code == 0 and alerts == [], (code, alerts)

code, alerts = run({}, "", "/mnt/good\n/mnt/bad")
assert code == 1 and "btrfs on /mnt/bad" in alerts[0] and "corruption_errs 2" in alerts[0] and "read_io" not in alerts[0], alerts

# A btrfs scrub or read that finds a bad block names the file.
code, alerts = run({}, "BTRFS warning (device sda1): checksum error at logical 1 on dev /dev/sda1 (path: photos/a.jpg)\n")
assert code == 1 and "photos/a.jpg" in alerts[0], alerts

code, alerts = run({}, "BTRFS warning (device sda1): space cache v1 is being deprecated\n")   # harmless: no alert
assert code == 0 and alerts == [], (code, alerts)

code, alerts = run({}, "")   # no ext4 filesystem mounted
assert code == 0 and alerts == [], (code, alerts)

subprocess.run(["rm", "-rf", str(work)], check=True)
print("disk-check.sh: all cases passed")
