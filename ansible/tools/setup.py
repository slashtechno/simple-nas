#!/usr/bin/env python3
"""First-run setup for one host: `just setup <host>`. Standard library only.

  - creates .vault-pass (a random password) if it is missing,
  - creates config/ from config.example/ if it is missing (inventory.yml and group_vars/all/vars.yml), and
    config/host_vars/<host>/vars.yml if that is missing,
  - fills the secrets that are random strings (letters and digits, or hex where the example says hex) (database passwords,
    tokens, the restic password) in the two vault files, creating them if needed and adding only the names that are
    missing, never changing one that exists,
  - starts vault_users with four logins: `you` for the login page, `you-dav` for Copyparty, `you-phone` for the ntfy app,
    each with a random password, and `hosts`, every host's alerts, with a random token.

It does not touch the host and never prints a secret. Every other secret in the examples (Cloudflare, GitHub, Google
Drive, optional ones) is listed at the end; add the ones your stacks use with `just edit vault`.
"""
import os
import re
import secrets
import shutil
import string
import subprocess
import sys
from pathlib import Path

ANSIBLE = Path(__file__).resolve().parent.parent
REPO = ANSIBLE.parent
CONFIG = REPO / "config"
VAULT_PASS = CONFIG / ".vault-pass"
EXAMPLE = REPO / "config.example"
GROUP_VAULT = (CONFIG / "group_vars/all/vault.yml", EXAMPLE / "group_vars/all/vault.yml")
# The example host is named pi in config.example/inventory.yml.
HOST_EXAMPLE = EXAMPLE / "host_vars/pi"
# A one-line secret in an example file. It is made at random when the example says to generate it (or is an ntfy token);
# any other, such as an API key made in an app, is left to the owner.
LINE = re.compile(r'^(vault_[a-z0-9_]+): "(.*)"$')
PLACEHOLDER = re.compile(r"^change-me-generate|^tk_")
# The first logins, the names the example host's vars.yml uses: you (the login page), you-dav (Copyparty over WebDAV
# and its host port), you-phone (the ntfy app) and hosts (every host's alerts). Others are added by hand (docs/login.md).
STARTER_USERS = (
    "\n  you:"
    '\n    password: "{you}"'
    "\n    tinyauth_login: true"
    "\n  you-dav:"
    '\n    password: "{dav}"'
    "\n  you-phone:"
    '\n    password: "{phone}"'
    "\n  hosts:"
    '\n    token: "{token}"'
)


def random_value(example):
    if example.startswith("tk_"):   # an ntfy token: "tk_" and 29 letters or digits
        return "tk_" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(29))
    hex_bytes = re.search(r"hex-(\d+)", example)   # "...openssl-rand-hex-32": 32 bytes as hex (Garage needs this)
    if hex_bytes:
        return secrets.token_hex(int(hex_bytes.group(1)))
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(40))


def vault(*args, stdin=None):
    """Run ansible-vault. A failure is a plain message, like the rest of this script, not a traceback."""
    env = {**os.environ, "ANSIBLE_VAULT_PASSWORD_FILE": str(VAULT_PASS)}
    result = subprocess.run(["ansible-vault", *args], input=stdin, capture_output=True, text=True, env=env)
    if result.returncode != 0:
        sys.exit(f"ansible-vault {args[0]} failed: {result.stderr.strip()}\n"
                 "Either config/.vault-pass is not the password this vault was made with, or the file is not encrypted "
                 "(an encrypted vault starts with $ANSIBLE_VAULT; docs/config.md).")
    return result.stdout


def fill(vault_file, example):
    """Add the random secrets missing from vault_file. Returns the names added and the names left to the owner."""
    wanted, manual = {}, []
    for line in example.read_text().splitlines():
        match = LINE.match(line)
        if match and PLACEHOLDER.search(match.group(2)):
            wanted[match.group(1)] = '"' + random_value(match.group(2)) + '"'
        elif line == "vault_users:":
            wanted["vault_users"] = STARTER_USERS.format(you=random_value("")[:24], dav=random_value("")[:24],
                                                          phone=random_value("")[:24], token=random_value("tk_"))
        else:
            name = re.match(r"^(vault_[a-z0-9_]+):", line)
            if name:
                manual.append(name.group(1))

    if vault_file.exists():
        text = vault("view", str(vault_file))
        had_file = True
    else:
        text = "---\n"
        had_file = False
    present = set(re.findall(r"^(vault_[a-z0-9_]+):", text, re.M))
    added = [name for name in wanted if name not in present]
    manual = [name for name in manual if name not in present]
    if added:
        text = text.rstrip("\n") + "\n" + "".join(f"{name}: {wanted[name]}\n" for name in added)
        vault_file.parent.mkdir(parents=True, exist_ok=True)
        vault("encrypt", "--output", str(vault_file), "-", stdin=text)
    return added, manual, had_file


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: just setup <host>   (the host's name in config/inventory.yml)")
    host = sys.argv[1]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", host):
        sys.exit(f"{host!r} is not a host name")

    if not VAULT_PASS.exists():
        existing = sorted(CONFIG.glob("group_vars/*/vault.yml")) + sorted(CONFIG.glob("host_vars/*/vault.yml"))
        if existing:
            sys.exit(f"{existing[0].relative_to(REPO)} exists but config/.vault-pass does not: put the existing vault "
                     "password in config/.vault-pass (a new one could not open it).")
        CONFIG.mkdir(exist_ok=True)
        with open(os.open(VAULT_PASS, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(32) + "\n")
        print(f"Created {VAULT_PASS.relative_to(REPO)}. Copy it into your password manager now: every vault file")
        print("needs it, and the restic backups cannot be read without the vault.")

    for name in ("inventory.yml", "group_vars/all/vars.yml"):
        if not (CONFIG / name).exists():
            (CONFIG / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(EXAMPLE / name, CONFIG / name)
            print(f"Created config/{name} from config.example: put your values in it.")

    host_dir = CONFIG / "host_vars" / host
    host_dir.mkdir(parents=True, exist_ok=True)
    host_vars = host_dir / "vars.yml"
    if not host_vars.exists():
        shutil.copy(HOST_EXAMPLE / "vars.yml", host_vars)
        print(f"Created {host_vars.relative_to(REPO)}: set the drives and the stacks you want.")

    manual_all = []
    for vault_file, example in (GROUP_VAULT, (host_dir / "vault.yml", HOST_EXAMPLE / "vault.yml")):
        added, manual, had_file = fill(vault_file, example)
        shown = vault_file.relative_to(REPO)
        if added:
            print(f"{shown}: {'added' if had_file else 'created with'} {', '.join(added)}")
        else:
            print(f"{shown}: nothing to add")
        manual_all += [(shown, name) for name in manual]

        if "vault_users" in added:
            print("  Your logins are `you` (the login page), `you-dav` (Copyparty) and `you-phone` (the ntfy app), each with a")
            print("  random password: read them with `just edit vault --all`. To use your own names, rename them there and")
            print("  in app_users, ntfy_access and copyparty_folders in the host's vars.yml.")

    if not re.search(rf"^\s+{re.escape(host)}:", (CONFIG / "inventory.yml").read_text(), re.M):
        print(f"\nconfig/inventory.yml has no host {host!r}: add it, or rename the example entry (docs/setup.md, step 3).")

    if manual_all:
        print("\nSecrets only you can supply (see the comments in config.example's vault.yml files). Add the ones your")
        print("stacks use with `just edit vault`:")
        for shown, name in manual_all:
            print(f"  {shown}: {name}")


main()
