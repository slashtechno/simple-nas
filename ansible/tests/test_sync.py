"""tools/sync.py against two fake hosts (folders on this machine) and two laptops: push, pull, conflicts and --force.
Run by `just _test`. Touches no real host."""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location("sync_tool", Path(__file__).resolve().parent.parent / "tools/sync.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def fake_ssh(target, command, data=None):
    home = ROOT / "hosts" / target
    home.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(["bash", "-c", command], cwd=home, input=data, capture_output=True)
    if result.returncode != 0:
        raise ConnectionError(result.stderr.decode())
    return result.stdout


tool.ssh = fake_ssh
tool.hosts = lambda: {"a": "a", "b": "b"}


def run(laptop, *argv):
    """Run one command as `laptop`, whose config/ is ROOT/<laptop>. Returns the exit message, or None on success."""
    tool.CONFIG = ROOT / laptop
    tool.STATE = tool.CONFIG / ".sync.json"
    sys.argv = ["sync.py", *argv]
    try:
        tool.main()
    except SystemExit as stop:
        return str(stop)
    return None


def write(laptop, rel, text):
    (ROOT / laptop / rel).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / laptop / rel).write_text(text)


def read(laptop, rel):
    return (ROOT / laptop / rel).read_text()


write("one", "inventory.yml", "v1")
write("one", "group_vars/all/vault.yml", "shared v1")
write("one", "host_vars/a/vault.yml", "a only")
write("one", "host_vars/b/vault.yml", "b only")
write("one", ".vault-pass", "the vault password")
assert run("one", "push") is None
# Each host has the shared files and its own vault, not the other host's.
snap_a = next((ROOT / "hosts/a" / tool.REMOTE).iterdir())
assert (snap_a / "host_vars/a/vault.yml").exists() and not (snap_a / "host_vars/b/vault.yml").exists()
# The vault password never leaves the laptop.
assert not list((ROOT / "hosts").rglob(".vault-pass"))

# A second laptop with nothing gets everything.
assert run("two", "pull") is None
assert read("two", "group_vars/all/vault.yml") == "shared v1" and read("two", "host_vars/b/vault.yml") == "b only"

# Laptop two changes the vault and pushes; laptop one pulls it.
write("two", "group_vars/all/vault.yml", "shared v2")
assert run("two", "push") is None
assert run("one", "pull") is None and read("one", "group_vars/all/vault.yml") == "shared v2"

# Both change it: the second to sync is refused, in either direction.
write("one", "group_vars/all/vault.yml", "shared v3 from one")
write("two", "group_vars/all/vault.yml", "shared v3 from two")
snapshots = len(list((ROOT / "hosts/a" / tool.REMOTE).iterdir()))
assert run("one", "push") is None
assert len(list((ROOT / "hosts/a" / tool.REMOTE).iterdir())) == snapshots + 1   # the older one stays
message = run("two", "push")
assert message and "group_vars/all/vault.yml" in message, message
message = run("two", "pull")
assert message and "changed both" in message, message
assert read("two", "group_vars/all/vault.yml") == "shared v3 from two"

# pull --force takes the host's copy and keeps the local one aside.
assert run("two", "pull", "--force") is None
assert read("two", "group_vars/all/vault.yml") == "shared v3 from one"
kept = list((ROOT / "two/.sync-backup").rglob("vault.yml"))
assert len(kept) == 1 and kept[0].read_text() == "shared v3 from two"

# A change on one side only is not a conflict, and an unchanged push writes no new snapshot.
before = len(list((ROOT / "hosts/a" / tool.REMOTE).iterdir()))
assert run("one", "push") is None
assert len(list((ROOT / "hosts/a" / tool.REMOTE).iterdir())) == before
assert json.loads((ROOT / "one/.sync.json").read_text())["a"]["inventory.yml"]

# A file deleted on one laptop is deleted on the other at its next pull, with a copy kept aside.
write("one", "stacks/old/compose.yml", "old")
assert run("one", "push") is None and run("two", "pull") is None and read("two", "stacks/old/compose.yml") == "old"
(ROOT / "one/stacks/old/compose.yml").unlink()
assert run("one", "push") is None and run("two", "pull") is None
assert not (ROOT / "two/stacks/old/compose.yml").exists()
assert [p.read_text() for p in (ROOT / "two/.sync-backup").rglob("compose.yml")] == ["old"]

# A git folder anywhere in config/ (a cloned stack) is not sent, and a push keeps the 20 newest snapshots.
write("one", "stacks/cloned/.git/HEAD", "ref")
for n in range(25):
    write("one", "inventory.yml", f"v{n}")
    assert run("one", "push") is None
names = sorted(p.name for p in (ROOT / "hosts/a" / tool.REMOTE).iterdir())
assert len(names) == tool.KEEP and not any(".git" in str(p) for p in (ROOT / "hosts").rglob("*")), names
assert run("two", "pull") is None and read("two", "inventory.yml") == "v24"

# An unreachable host is skipped, not fatal.
tool.hosts = lambda: {"a": "a", "gone": "gone"}
real_ssh = tool.ssh
tool.ssh = lambda target, command, data=None: (_ for _ in ()).throw(ConnectionError("down")) if target == "gone" else real_ssh(target, command, data)
assert run("one", "push") is None

# A wiped host (no snapshot) is no conflict: a local edit then pushes and pulls without --force.
tool.hosts = lambda: {"a": "a"}
tool.ssh = real_ssh
assert run("one", "wipe", "a") is None
write("one", "inventory.yml", "edited after the wipe")
assert run("one", "pull") is None and run("one", "push") is None

# Wiping a host that is down says so in one line, not a traceback.
tool.hosts = lambda: {"a": "a", "gone": "gone"}
tool.ssh = lambda target, command, data=None: (_ for _ in ()).throw(ConnectionError("down")) if target == "gone" else real_ssh(target, command, data)
message = run("one", "wipe", "gone")
assert message and "not reachable" in message, message
tool.ssh = real_ssh

# A word a command does not take is refused, not ignored: `push pinas` would push to every host.
for argv in (("push", "a"), ("diff", "--dry-run")):
    message = run("one", *argv)
    assert message and "every host" in message, (argv, message)

# A host that names a file outside config/ is refused before anything is written.
bad = ROOT / "hosts/a" / tool.REMOTE / "99999999T999999.999999Z"
bad.mkdir()
(bad / "MANIFEST").write_text("0" * 64 + "  ../../evil\n")
tool.hosts = lambda: {"a": "a"}
message = run("one", "pull")
assert message and "outside config/" in message and not (ROOT / "evil").exists(), message
# ...as is one that names the vault password, so a host cannot replace it.
for name in (".vault-pass", "./.VAULT-PASS"):   # macOS ignores case
    (bad / "MANIFEST").write_text("0" * 64 + f"  {name}\n")
    message = run("one", "pull")
    assert message and read("one", ".vault-pass") == "the vault password", (name, message)

shutil.rmtree(ROOT)
print("sync.py: all cases passed")
