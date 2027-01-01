"""The values the deploy writes in each stack's .env (roles/stacks/templates/env.j2), where Compose finds its ${...}.

vars.yml and the vault go in, {NAME: value} comes out. Each function is one filter, as in derived.py.
"""

import glob
import os
import re
from urllib.parse import quote

from ansible.errors import AnsibleFilterError


def folders_in(parents):
    """The names of the folders in each of `parents`, a parent that does not exist left out: every stack there is a folder for."""
    return sorted({entry.name for parent in parents if os.path.isdir(parent) for entry in os.scandir(parent) if entry.is_dir()})


def _gets(stack, name, stack_names):
    """Whether `stack` may use the setting `name`: every stack a shared_ one, otherwise the stack with the longest matching name."""
    owners = [other for other in stack_names if name.startswith(other.replace("-", "_") + "_")]
    return name.startswith("shared_") or (bool(owners) and max(owners, key=len) == stack)


def stack_secrets(vault, stack, stack_names):
    """The .env lines a stack gets from the vault, {NAME: value}: vault_immich_db_password is IMMICH_DB_PASSWORD.

    `vault` is {vault name: value}. A name belongs to the stack with the longest matching name, so vault_gitea_runner_token
    is gitea-runner's when `stack_names` has both gitea and gitea-runner. vault_shared_<what> is every stack's. An empty value
    gives no line.
    """
    secrets = {}
    for name, value in vault.items():
        if not _gets(stack, name.removeprefix("vault_"), stack_names) or value in ("", None):
            continue
        secrets[name[len("vault_"):].upper()] = str(value)
    return secrets


def stack_settings(settings, stack, stack_names):
    """The .env lines a stack gets from vars.yml, {NAME: value}: myapp_port is MYAPP_PORT.

    `settings` is {setting name: value}. As with secrets, a name belongs to the stack with the longest matching name.
    shared_<what> is every stack's.
    """
    lines = {}
    for name, value in settings.items():
        if not _gets(stack, name, stack_names) or value in ("", None):
            continue
        if isinstance(value, (list, dict)):
            raise AnsibleFilterError(f"{stack}: ${{{name.upper()}}} can't be filled in, because the setting {name} is a list or "
                                     "has entries of its own. A compose file can use only text, a number or true/false.")
        lines[name.upper()] = str(value).lower() if isinstance(value, bool) else str(value)
    return lines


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

    `target` is its entry in alert_targets, {url, user, password}. MYAPP_ALERT_URL, MYAPP_ALERT_USER and
    MYAPP_ALERT_PASSWORD are for an app that posts to ntfy itself; MYAPP_ALERT_SHOUTRRR is all of it in one address, for an
    app that sends through Shoutrrr: http://host:8090/alerts is ntfy://<user>:<password>@host:8090/alerts?scheme=http.
    """
    if not target or not target["url"]:
        return {}
    prefix = stack.replace("-", "_").upper()
    scheme, address = target["url"].split("://", 1)
    login = f"{quote(target['user'], safe='')}:{quote(target['password'], safe='')}@" if target["user"] else ""
    lines = {f"{prefix}_ALERT_URL": target["url"], f"{prefix}_ALERT_SHOUTRRR": f"ntfy://{login}{address}?scheme={scheme}"}
    if target["user"]:
        lines |= {f"{prefix}_ALERT_USER": target["user"], f"{prefix}_ALERT_PASSWORD": target["password"]}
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
            "stack_settings": stack_settings,
            "names_used": names_used,
            "alert_env": alert_env,
            "env_value": env_value,
        }
