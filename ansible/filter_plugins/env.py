"""The values the deploy writes in each stack's .env (roles/stacks/templates/env.j2), where Compose finds its ${...}.

vars.yml and the vault go in, {NAME: value} comes out. Each function is one filter, as in worked_out.py.
"""

import glob
import os
import re

from ansible.errors import AnsibleFilterError


def folders_in(parents):
    """The names of the folders in each of `parents`, a parent that does not exist left out: every stack there is a folder for."""
    return sorted({entry.name for parent in parents if os.path.isdir(parent) for entry in os.scandir(parent) if entry.is_dir()})


def stack_secrets(vault, stack, stack_names):
    """The .env lines a stack gets from the vault, {NAME: value}: vault_immich_db_password is IMMICH_DB_PASSWORD.

    `vault` is {vault name: value}. A name belongs to the stack with the longest matching name, so vault_gitea_runner_token
    is gitea-runner's when `stack_names` has both gitea and gitea-runner. An empty value gives no line.
    """
    def prefix(name):
        return f"vault_{name.replace('-', '_')}_"

    secrets = {}
    for name, value in vault.items():
        owners = [other for other in stack_names if name.startswith(prefix(other))]
        if not owners or max(owners, key=len) != stack or value in ("", None):
            continue
        if isinstance(value, (dict, list)):
            raise AnsibleFilterError(f"{name} goes to the {stack} stack as one .env line, so it must be a text, not a list or mapping.")
        secrets[name[len("vault_"):].upper()] = str(value)
    return secrets


def names_used(files, stack_dir):
    """The names of the ${...} in a stack's compose files (compose_files) and in any other .yml in its folder, which they may
    extend or include. Only the secrets named there go to the host: a token only a deploy needs stays on your computer."""
    others = glob.glob(f"{stack_dir}/**/*.yml", recursive=True) + glob.glob(f"{stack_dir}/**/*.yaml", recursive=True)
    names = set()
    for path in {file["src"] for file in files if os.path.isfile(file["src"])} | set(others):
        with open(path, encoding="utf-8", errors="replace") as file:
            names |= set(re.findall(r"\$\{?([A-Z][A-Z0-9_]*)", file.read()))
    return sorted(names)


def alert_env(target, stack):
    """The .env lines of a stack with a <stack>_alert_to setting, {NAME: value}; {} when it sends no alerts.

    `target` is its entry in alert_targets, {url, token}. MYAPP_ALERT_URL and MYAPP_ALERT_TOKEN are for an app that posts to
    ntfy itself; MYAPP_ALERT_SHOUTRRR is both in one address, for an app that sends through Shoutrrr:
    http://host:8090/alerts with a token is ntfy://:<token>@host:8090/alerts?scheme=http.
    """
    if not target or not target["url"]:
        return {}
    prefix = stack.replace("-", "_").upper()
    scheme, address = target["url"].split("://", 1)
    login = f":{target['token']}@" if target["token"] else ""
    lines = {f"{prefix}_ALERT_URL": target["url"], f"{prefix}_ALERT_SHOUTRRR": f"ntfy://{login}{address}?scheme={scheme}"}
    if target["token"]:
        lines[f"{prefix}_ALERT_TOKEN"] = target["token"]
    return lines


def env_value(value):
    """A value as Compose reads it back unchanged from a .env file: in double quotes, with \\, " and $ escaped, unless it is plain."""
    value = str(value)
    if re.fullmatch(r"[A-Za-z0-9_./:@%+=,-]*", value):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$") + '"'


class FilterModule:
    """Tells Ansible the filters this file adds."""

    def filters(self):
        return {
            "folders_in": folders_in,
            "stack_secrets": stack_secrets,
            "names_used": names_used,
            "alert_env": alert_env,
            "env_value": env_value,
        }
