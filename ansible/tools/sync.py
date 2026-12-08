#!/usr/bin/env python3
"""Keep config/ the same on every laptop, through the hosts: `just sync <command>`. Standard library only.

  just sync push          upload config/ to every host as a new snapshot (each host gets the shared files and its own
                          vault, and keeps its 20 newest snapshots)
  just sync pull          download what changed on the hosts since your last push or pull
  just sync diff          list the files that differ between config/ and each host's latest snapshot
  just sync list          list each host's snapshots
  just sync wipe <host>   delete the copies of config/ kept on one host

`just deploy` pulls, then pushes, before the playbook runs; `just edit vault` pulls before the edit and pushes after. A host keeps its snapshots in ~/.simple-nas/config/, readable
only by the deploy user. Vault files stay encrypted: the vault password (config/.vault-pass) never leaves your laptops; the
sync neither sends nor takes it. A host gets no other host's vault.yml.

There is no merging. A file changed both here and on a host since the last sync is a conflict, and the command stops.
`pull --force` takes the host's copy and keeps yours in config/.sync-backup/; `push --force` uploads yours, and the host's
copy stays in its older snapshot. A file deleted on one laptop is deleted on the others at their next pull, unless they
changed it (the deleted copy goes to config/.sync-backup/). config/.sync.json records what each host had at the last sync.
"""
import hashlib
import io
import json
import shlex
import shutil
import subprocess
import sys
import tarfile
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ANSIBLE = Path(__file__).resolve().parent.parent
CONFIG = ANSIBLE.parent / "config"
STATE = CONFIG / ".sync.json"
REMOTE = ".simple-nas/config"   # under the deploy user's home on each host
KEEP = 20


def fail(message):
    sys.exit(f"sync: {message}")


def hosts():
    """{inventory name: ssh target} for every host in config/inventory.yml."""
    if not shutil.which("ansible-inventory"):
        fail("Ansible is not installed (docs/setup.md#1-install-the-tools-on-the-laptop).")
    if not (CONFIG / "inventory.yml").is_file() or not (CONFIG / ".vault-pass").is_file():
        fail("config/ needs inventory.yml and .vault-pass to find the hosts. On a new laptop: docs/config.md#set-up-a-second-laptop.")
    out = subprocess.run(["ansible-inventory", "--list", "--vault-password-file", str(CONFIG / ".vault-pass")],
                         cwd=ANSIBLE, capture_output=True, text=True)
    if out.returncode != 0:
        fail(f"ansible-inventory failed: {out.stderr.strip()}")
    hostvars = json.loads(out.stdout)["_meta"]["hostvars"]
    return {name: (f"{v['ansible_user']}@" if "ansible_user" in v else "") + v.get("ansible_host", name)
            for name, v in sorted(hostvars.items())}


def ssh(target, command, data=None):
    result = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=accept-new", target, command],
                            input=data, capture_output=True)
    if result.returncode != 0:
        raise ConnectionError(result.stderr.decode().strip() or f"exit {result.returncode}")
    return result.stdout


def local_files(host):
    """{path in config/: sha256} of the files this host keeps: all but the sync's own and other hosts' vault.yml."""
    found = {}
    for path in sorted(CONFIG.rglob("*")):
        rel = path.relative_to(CONFIG).as_posix()
        lower = rel.lower()
        if (not path.is_file() or lower.startswith((".sync", ".vault-pass")) or ".git" in lower.split("/")
                or "/__pycache__/" in rel):
            continue
        if rel.startswith("host_vars/") and rel.endswith("/vault.yml") and rel.split("/")[1] != host:
            continue
        found[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def latest(target):
    """(snapshot name, {path: sha256}) of the host's newest snapshot, or (None, {})."""
    text = ssh(target, f"d={REMOTE}; s=$(ls -1 $d 2>/dev/null | tail -n 1); [ -z \"$s\" ] || {{ echo $s; cat $d/$s/MANIFEST; }}")
    lines = text.decode().splitlines()
    if not lines:
        return None, {}
    files = dict(reversed(line.split("  ", 1)) for line in lines[1:])
    # The host names the files a pull writes: refuse any outside config/, the vault password, and any in a git folder,
    # whatever its case (macOS ignores case; a hook would run on the laptop). A host is not trusted with the laptop.
    for rel in files:
        parts = PurePosixPath(rel).parts   # drops ./ and doubled slashes
        lower = [part.lower() for part in parts]
        if (not rel or rel.startswith("/") or ".." in parts or ".git" in lower
                or "/".join(lower).startswith((".sync", ".vault-pass")) or not rel.isprintable()):
            fail(f"{target}'s snapshot {lines[0]} names a file outside config/, or one only laptops keep: {rel!r}. Inspect it before pulling.")
    return lines[0], files


def conflicts(base, mine, theirs):
    """The files both sides changed differently since the last sync (base)."""
    return sorted(p for p in set(mine) | set(theirs)
                  if mine.get(p) != theirs.get(p) and mine.get(p) != base.get(p) and theirs.get(p) != base.get(p))


def push(target, host, state, force):
    mine = local_files(host)
    snapshot, theirs = latest(target)
    # A host with no snapshot (wiped, or new) has nothing that could clash.
    clash = conflicts(state.get(host, {}), mine, theirs) if snapshot else []
    if clash and not force:
        fail(f"{host} has changes you do not: {', '.join(clash)}. Run `just sync pull` first (or push --force).")
    if mine != theirs:
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            for rel in mine:
                tar.add(CONFIG / rel, arcname=rel)
            manifest = "".join(f"{sha}  {rel}\n" for rel, sha in mine.items()).encode()
            info = tarfile.TarInfo("MANIFEST")
            info.size = len(manifest)
            tar.addfile(info, io.BytesIO(manifest))
        snapshot = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")   # sorts in time order
        # Unpacked under a hidden name, then renamed: a dropped connection leaves no half snapshot as the newest. The oldest
        # beyond KEEP are deleted.
        new = f"{REMOTE}/.new-{snapshot}"
        ssh(target, f"umask 077 && mkdir -p {new} && tar -xzf - -C {new} && mv {new} {REMOTE}/{snapshot}"
                    f" && cd {REMOTE} && rm -rf .new-* && ls -1 | sort -r | tail -n +{KEEP + 1} | while read -r old; do rm -rf \"$old\"; done", buffer.getvalue())
        print(f"{host}: pushed {len(mine)} files as {snapshot}")
    state[host] = mine


def pull(target, host, state, force):
    snapshot, theirs = latest(target)
    base, mine = state.get(host, {}), local_files(host)
    clash = conflicts(base, mine, theirs) if snapshot else []
    if clash and not force:
        fail(f"{', '.join(clash)} changed both here and on {host}. Push yours with --force, or pull --force to take {host}'s.")
    backup = CONFIG / ".sync-backup" / time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    for rel, sha in theirs.items():
        if sha != mine.get(rel) and (sha != base.get(rel) or rel in clash):
            if rel in mine and rel in clash:
                (backup / rel).parent.mkdir(parents=True, exist_ok=True)
                (backup / rel).write_bytes((CONFIG / rel).read_bytes())
            (CONFIG / rel).parent.mkdir(parents=True, exist_ok=True)
            (CONFIG / rel).write_bytes(ssh(target, "cat " + shlex.quote(f"{REMOTE}/{snapshot}/{rel}")))
            print(f"{host}: took {rel}" + (" (yours is in config/.sync-backup/)" if rel in clash and rel in mine else ""))
    # A file the host had at the last sync and no longer has was deleted on another laptop: delete it here too, unless it
    # changed here since. Not when the host has no snapshot at all (wiped, or new), which says nothing about any file.
    if snapshot:
        for rel, sha in base.items():
            if rel not in theirs and mine.get(rel) == sha:
                (backup / rel).parent.mkdir(parents=True, exist_ok=True)
                (CONFIG / rel).replace(backup / rel)
                print(f"{host}: deleted {rel}, deleted on another laptop (a copy is in config/.sync-backup/)")
    state[host] = theirs


def main():
    args = [a for a in sys.argv[1:] if a != "--force"]
    force = "--force" in sys.argv
    command = args[0] if args else ""
    if not command:
        print(__doc__.strip())
        return
    if command not in ("push", "pull", "diff", "list", "wipe"):
        fail(f"no command {command!r}. Commands: push, pull, diff, list, wipe <host> (`just sync` alone explains them).")
    if command != "wipe" and len(args) != 1:
        fail(f"{command} takes no word but --force: it covers every host in the inventory.")
    targets = hosts()
    if command == "wipe":
        if len(args) != 2 or args[1] not in targets:
            fail("usage: just sync wipe <host>")
        try:
            ssh(targets[args[1]], f"rm -rf {REMOTE}")
        except ConnectionError as error:
            fail(f"{args[1]}: not reachable ({error}); its copies of config/ stay on it.")
        print(f"{args[1]}: every snapshot deleted")
        return
    CONFIG.mkdir(exist_ok=True)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    for host, target in targets.items():
        try:
            if command == "push":
                push(target, host, state, force)
            elif command == "pull":
                pull(target, host, state, force)
            elif command == "diff":
                theirs = latest(target)[1]
                mine = local_files(host)
                changed = sorted(p for p in set(mine) | set(theirs) if mine.get(p) != theirs.get(p))
                print(f"{host}: " + (", ".join(changed) if changed else "the same"))
            elif command == "list":
                print(f"{host}:\n" + ssh(target, f"ls -1 {REMOTE} 2>/dev/null || true").decode())
        except ConnectionError as error:
            print(f"{host}: skipped, not reachable ({error})", file=sys.stderr)
    if command in ("push", "pull"):
        STATE.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
