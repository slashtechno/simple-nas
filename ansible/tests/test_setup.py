"""tools/setup.py (`just setup`) on a fresh copy of the repo: what a first run creates, and that a rerun changes nothing.
Run by `just _test`. Needs ansible-vault; touches no real config/ and no host."""
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ANSIBLE = Path(__file__).resolve().parent.parent
repo = Path(tempfile.mkdtemp())
(repo / "ansible/tools").mkdir(parents=True)
shutil.copy(ANSIBLE / "tools/setup.py", repo / "ansible/tools/setup.py")
shutil.copytree(ANSIBLE.parent / "config.example", repo / "config.example")
config = repo / "config"


def setup(host):
    return subprocess.run([sys.executable, "-I", repo / "ansible/tools/setup.py", host], capture_output=True, text=True)


first = setup("nas")
assert first.returncode == 0, first.stderr
assert stat.S_IMODE((config / ".vault-pass").stat().st_mode) == 0o600
for name in ("inventory.yml", "group_vars/all/vars.yml", "host_vars/nas/vars.yml"):
    assert (config / name).is_file(), name
for name in ("group_vars/all/vault.yml", "host_vars/nas/vault.yml"):
    assert (config / name).read_text().startswith("$ANSIBLE_VAULT"), f"{name} is not encrypted"
assert "Created config/.vault-pass" in first.stdout, first.stdout
assert "config/inventory.yml has no host 'nas'" in first.stdout, first.stdout   # the example names its host pi
# A "change-me-generate..." or "tk_" example value is made at random; any other is left to the owner, who is told.
made, _, left = first.stdout.partition("Secrets only you can supply")
for name in ("vault_immich_db_password", "vault_ntfy_token", "vault_garage_rpc_secret"):
    assert name in made and name not in left, (name, first.stdout)
for name in ("vault_immich_api_key", "vault_ntfy_user"):
    assert name in left and name not in made, (name, first.stdout)

# A rerun adds nothing and changes no file.
before = {p: p.read_bytes() for p in config.rglob("*") if p.is_file()}
again = setup("nas")
assert again.returncode == 0 and again.stdout.count("nothing to add") == 2, again.stdout
assert before == {p: p.read_bytes() for p in config.rglob("*") if p.is_file()}

# Vaults without their password: refused, not replaced by a new password that cannot open them.
(config / ".vault-pass").unlink()
lost = setup("nas")
assert lost.returncode != 0 and "config/.vault-pass does not" in lost.stderr, lost.stderr
assert not (config / ".vault-pass").exists()

shutil.rmtree(repo)
print("setup.py: all cases passed")
