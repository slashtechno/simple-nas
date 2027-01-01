#!/usr/bin/env python3
"""Names each setting in config/ that does nothing: a misspelt one, which no role or stack reads, and one that a role
fixes or works out itself (its vars/main.yml), which the deploy ignores.

  python3 tools/check_config.py                     checks ../config
  python3 tools/check_config.py ../config.example   checks another folder of the same shape

Reads only the vars.yml files, never a vault. `just check` fails on what it finds; `just deploy` and `just preview` only
print it, because a setting of a role from Ansible Galaxy (docker_edition) is read by no file here. Standard library only.
"""
import re
import sys
from pathlib import Path

ANSIBLE = Path(__file__).resolve().parent.parent
CONFIG = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ANSIBLE.parent / "config"


def top_level_keys(path):
    return re.findall(r"^([a-z][a-z0-9_]*):", path.read_text(), re.M)


words_used = set()
for folder in (ANSIBLE / "roles", ANSIBLE / "stacks", CONFIG / "stacks"):
    for path in [*folder.rglob("*.yml"), *folder.rglob("*.j2")]:
        code = [line for line in path.read_text().splitlines() if not line.lstrip().startswith("#")]
        words_used |= set(re.findall(r"[a-z][a-z0-9_]*", "\n".join(code)))
# Read by its ending, not by name: <stack>_alert_to of any stack (alert_targets in roles/base/vars/main.yml).
stack_folders = [*(ANSIBLE / "stacks").iterdir(), *(CONFIG / "stacks").glob("*")]
words_used |= {folder.name.replace("-", "_") + "_alert_to" for folder in stack_folders}
# Read as ${MYAPP_PORT} in myapp's compose files: the setting myapp_port. Any stack's can read shared_<what>.
for folder in stack_folders:
    for path in folder.glob("*.yml"):
        names = re.findall(r"\$\{?([A-Z][A-Z0-9_]*)", path.read_text())
        words_used |= {name.lower() for name in names if name.lower().startswith((folder.name.replace("-", "_") + "_", "shared_"))}
derived = {name for path in ANSIBLE.glob("roles/*/vars/main.yml") for name in top_level_keys(path)}

problems = []
for path in [*CONFIG.glob("group_vars/*/vars.yml"), *CONFIG.glob("host_vars/*/vars.yml")]:
    shown = path.relative_to(CONFIG.parent)
    for name in top_level_keys(path):
        if name in derived:
            problems.append(f"{name} in {shown} is ignored: a role's vars/main.yml fixes it or works it out")
        # ansible_*: Ansible's own, such as ansible_port. vault_*: an app's secret borrowed from another entry (docs/apps.md);
        # the deploy itself stops for a name that is missing.
        elif name not in words_used and not name.startswith(("ansible_", "vault_")):
            problems.append(f"{name} in {shown} is read by no role or stack: misspelt, or a setting that is gone (just settings {name.split('_')[0]})")

for problem in sorted(problems):
    print(f"WARNING: {problem}", file=sys.stderr)
sys.exit(1 if problems else 0)
