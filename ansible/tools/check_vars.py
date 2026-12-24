#!/usr/bin/env python3
"""Checks that keep the defaults and the example config honest. Standard library only.

  - no setting has a default in two roles (the role imported later would silently win),
  - every `vault_*` name the roles and stacks use appears in a vault.yml of config.example,
  - so does every secret a shipped compose file names, `${IMMICH_DB_PASSWORD}` as vault_immich_db_password,
  - every setting with no default (`undef(hint=...)`) appears in config.example's vars.yml files.
"""
import re
import sys
from pathlib import Path

ANSIBLE = Path(__file__).resolve().parent.parent
REPO = ANSIBLE.parent
EXAMPLE = REPO / "config.example"
VAULT_EXAMPLES = sorted(EXAMPLE.glob("**/vault.yml"))
VARS_EXAMPLES = sorted(EXAMPLE.glob("**/vars.yml"))
ROLE_FILES = (sorted(ANSIBLE.glob("roles/*/defaults/main.yml")) + sorted(ANSIBLE.glob("roles/*/defaults/main/*.yml"))
              + sorted(ANSIBLE.glob("roles/*/vars/main.yml")))

problems = []

defined_in = {}
for path in ROLE_FILES:
    for name in re.findall(r"^([a-z][a-z0-9_]*):", path.read_text(), re.M):
        defined_in.setdefault(name, []).append(path.relative_to(ANSIBLE))
for name, paths in defined_in.items():
    if len(paths) > 1:
        problems.append(f"{name} has a default in {len(paths)} files: {', '.join(map(str, paths))}")

documented = set()
for path in VAULT_EXAMPLES:
    documented |= set(re.findall(r"^(vault_[a-z0-9_]+):", path.read_text(), re.M))
sources = [p for p in list(ANSIBLE.glob("roles/**/*")) + list(ANSIBLE.glob("stacks/**/*")) if p.is_file()]
sources += [ANSIBLE / "site.yml"]
for path in sources:
    try:
        text = path.read_text()
    except UnicodeDecodeError:
        continue
    for name in sorted(set(re.findall(r"\bvault_[a-z0-9_]+\b", text)) - documented):
        problems.append(f"{name} is used in {path.relative_to(ANSIBLE)} but is in no vault.yml of config.example")

for path in sorted(ANSIBLE.glob("stacks/*/compose*")):
    prefix = path.parent.name.replace("-", "_").upper() + "_"
    for name in sorted(set(re.findall(r"\$\{(" + prefix + r"(?!ALERT_)[A-Z0-9_]+)", path.read_text()))):
        if f"vault_{name.lower()}" not in documented:
            problems.append(f"${{{name}}} in {path.relative_to(ANSIBLE)} is vault_{name.lower()}, which is in no vault.yml of config.example")

example_keys = set()
for path in VARS_EXAMPLES:
    example_keys |= set(re.findall(r"^#?\s*([a-z][a-z0-9_]*):", path.read_text(), re.M))
for path in (p for p in ROLE_FILES if "/defaults/" in str(p)):   # vars/main.yml holds no settings, only guarded values
    # A setting's whole block, its indented continuation lines included (`name: >-` puts the value below).
    for block in re.finditer(r"^([a-z][a-z0-9_]*):(.*(?:\n[ \t].*)*)", path.read_text(), re.M):
        name = block.group(1)
        if "undef(hint=" in block.group(2) and name not in example_keys:
            problems.append(f"{name} has no default but is in no vars.yml of config.example")

for problem in problems:
    print(f"ERROR: {problem}", file=sys.stderr)
sys.exit(1 if problems else 0)
