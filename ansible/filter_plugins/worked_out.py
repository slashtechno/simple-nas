"""The lists and dicts worked out from settings that need a loop to build.

Each function is one filter: `{{ drives | mounts_by_role }}` calls mounts_by_role(drives). They are used in the roles'
vars/main.yml files and a few tasks (grep a name to find where). Ansible finds this file through `filter_plugins` in
ansible.cfg (https://docs.ansible.com/ansible/latest/plugins/filter.html). To try one by hand, in ansible/:

    python3 -c "from filter_plugins.worked_out import *; print(zones_of(['example.com'], 'git.example.com'))"
"""

import os
import re


def mounts_by_role(drives):
    """The mount point of each drive role that a `drives` entry claims: {role: mount}.

    Roles [fast] on /mnt/fast and [primary, backup] on /mnt/big give
    {'fast': '/mnt/fast', 'primary': '/mnt/big', 'backup': '/mnt/big'}.
    """
    mounts = {}
    for drive in drives:
        for role in drive.get("roles", []):
            mounts[role] = drive["mount"]
    return mounts


def prefix_each(items, prefix):
    """Each item with prefix put in front, as a list: ['a.com', 'b.com'] | prefix_each('git.') gives ['git.a.com', 'git.b.com']."""
    return [f"{prefix}{item}" for item in items]


def oauth_providers(environment):
    """The OAuth providers a Tinyauth environment sets up, by name, each once and in lower case.

    {'TINYAUTH_OAUTH_PROVIDERS_GITHUB_CLIENTID': 'x', 'TINYAUTH_OAUTH_PROVIDERS_GITHUB_CLIENTSECRET': 'y'} gives ['github'].
    """
    providers = []
    for name in environment:
        match = re.match(r"TINYAUTH_OAUTH_PROVIDERS_([A-Z0-9]+)_", name)
        if match and match.group(1).lower() not in providers:
            providers.append(match.group(1).lower())
    return providers


def each_mapped_to(keys, value):
    """A dict giving every key the same value: ['cloud-1', 'cloud-2'] | each_mapped_to(5) gives {'cloud-1': 5, 'cloud-2': 5}."""
    return {key: value for key in keys}


def data_mounts(drives):
    """The mount points of the drives that hold app data (role fast or primary), each once, in the order of `drives`."""
    mounts = []
    for drive in drives:
        roles = drive.get("roles", [])
        holds_data = "fast" in roles or "primary" in roles
        if holds_data and drive["mount"] not in mounts:
            mounts.append(drive["mount"])
    return mounts


def encrypted_pairs(folders):
    """Each encrypted folder with the hidden folder beside it that holds its encrypted files.

    ['/mnt/primary/photos/'] gives [{'mount': '/mnt/primary/photos', 'cipher': '/mnt/primary/.photos.gocryptfs'}].
    """
    pairs = []
    for folder in folders:
        mount = folder.rstrip("/")
        parent, name = os.path.dirname(mount), os.path.basename(mount)
        pairs.append({"mount": mount, "cipher": f"{parent}/.{name}.gocryptfs"})
    return pairs


def stack_dirs(stacks, shipped_dir, owner_dir):
    """Where each stack is read from, {stack: folder}: the shipped folder when there is one, else the owner's."""
    dirs = {}
    for stack in stacks:
        shipped = f"{shipped_dir}/{stack}"
        dirs[stack] = shipped if os.path.isdir(shipped) else f"{owner_dir}/{stack}"
    return dirs


def zones_of(zones, name):
    """The zones that `name` equals or is a subdomain of.

    Zones ['example.com', 'ample.com'] and name 'git.example.com' give ['example.com']; 'notexample.com' gives [].
    """
    return [zone for zone in zones if name == zone or name.endswith("." + zone)]


def names_outside(addresses, domain):
    """The names of `addresses` that are neither `domain` nor under it, each without its scheme, port or path.

    ['https://git.example.com:8443/x', 'nas.other.org'] and domain 'example.com' give ['nas.other.org'].
    """
    names = [re.sub(r"[:/].*$", "", re.sub(r"^https?://", "", address)) for address in addresses]
    return [name for name in names if not zones_of([domain], name)]


def paths_outside(dirs, paths):
    """The `dirs` that are neither one of `paths` nor inside one. No path ends in a slash.

    Dirs ['/data/photos', '/database'] and paths ['/data'] give ['/database'].
    """
    outside = []
    for directory in dirs:
        covered = any(directory == path or directory.startswith(path + "/") for path in paths)
        if not covered:
            outside.append(directory)
    return outside


def dir_settings(env_text):
    """The folders a stack's .env names: the value of each line whose name ends in _DIR, without a trailing slash.

    'TZ=UTC' and 'GITEA_DATA_DIR=/mnt/fast/gitea/' on two lines give ['/mnt/fast/gitea'].
    """
    dirs = []
    for line in env_text.splitlines():
        if re.match("[A-Z0-9_]+_DIR=", line):
            value = line.split("=", 1)[1].strip().strip("'\"")
            dirs.append(re.sub("/$", "", value))
    return dirs


def app_access(users, app_users, stacks, caddy_sites, private_domains, named_by_app):
    """Who may open each app: {app: [user names]} (docs/login.md#decide-who-may-open-an-app).

    The apps are every stack of the host, every app named in app_users, and every caddy_sites address behind the login.
    An app opens to the people app_users lists under "*" (every app) and under its own name, and to the people
    named_by_app gives it: {'copyparty': [...]} for an app whose own settings say who may use it. Nobody else; a name in
    app_users that is not one of `users` is left out (stacks/tinyauth/check.yml reports it).
    """
    def listed(name):   # a value that is not a list is reported by stacks/tinyauth/check.yml
        return app_users[name] if is_filled_list(app_users.get(name)) else []

    everything = listed("*")
    apps = list(stacks) + [app for app in app_users if app != "*"]

    # A site that is an app's own name (http://dockge.<first private domain>) is that app: one domain, one rule.
    first_domain = private_domains[0] if private_domains else ""
    own_names = [f"{app}.{first_domain}" for app in apps]
    for address, site in caddy_sites.items():
        behind_login = (site or {}).get("import") == "tinyauth_forwarder"
        if behind_login and re.sub("^https?://", "", address) not in own_names:
            apps.append(address)

    access = {}
    for app in dict.fromkeys(apps):
        allowed = everything + listed(app) + list(named_by_app.get(app, []))
        access[app] = [user["user"] for user in users if user["user"] in allowed]
    return access


def login_list(users):
    """vault_users, {name: {password, ...}}, as a list with each name in it: [{'user': name, 'password': ...}].

    {'you': {'password': 'x', 'tinyauth_login': True}} gives [{'user': 'you', 'password': 'x', 'tinyauth_login': True}].
    An entry that is not a mapping keeps only its name; roles/stacks/tasks/main.yml reports it.
    """
    if not isinstance(users, dict):
        return []
    return [{**(entry if isinstance(entry, dict) else {}), "user": name} for name, entry in users.items()]


def logins_matching(users, pattern):
    """The names of the `users` (login_list) whose password or token matches `pattern`."""
    names = []
    for user in users:
        secrets = [user.get("password"), user.get("token")]
        if any(isinstance(secret, str) and re.search(pattern, secret) for secret in secrets):
            names.append(user["user"])
    return names


def is_filled_list(value):
    """True for a list with something in it: ['bob'] is one; [], 'bob' and None are not."""
    return isinstance(value, list) and len(value) > 0


def access_not_lists(app_users):
    """The app_users entries whose value is not a list with something in it: {'garage': []} gives ['garage']."""
    return [app for app, allowed in app_users.items() if not is_filled_list(allowed)]


def apps_not_found(apps, sites, stack_folders):
    """The `apps` that are neither one of `sites` nor a stack in one of `stack_folders`."""
    missing = []
    for app in apps:
        is_stack = any(os.path.isdir(f"{folder}/{app}") for folder in stack_folders)
        if app not in sites and not is_stack:
            missing.append(app)
    return missing


def stacks_without_login(stacks, folders, owner_dir):
    """The `stacks` (`folders` is {stack: folder}, as stack_dirs gives it) whose files neither import Caddy's tinyauth_forwarder snippet nor read app_access.<stack>.

    The files are searched as written, not rendered: a label under an {% if %} counts.
    """
    without = []
    for stack in stacks:
        files = [
            f"{folders[stack]}/compose.yml",
            f"{folders[stack]}/compose.yml.j2",
            f"{folders[stack]}/.env.j2",
            f"{owner_dir}/{stack}/compose.override.yml",
        ]
        text = ""
        for file in files:
            if os.path.isfile(file):
                with open(file, encoding="utf-8") as handle:
                    text += handle.read() + "\n"
        if "tinyauth_forwarder" not in text and f"app_access.{stack}" not in text:
            without.append(stack)
    return without


def stacks_behind_login(stacks, folders):
    """The `stacks` (`folders` is {stack: folder}, as stack_dirs gives it) whose .env.j2 has a LOGIN_NETWORK line.

    The file is searched as written, not rendered: a line under an {% if %} counts.
    """
    behind = []
    for stack in stacks:
        env = f"{folders[stack]}/.env.j2"
        if os.path.isfile(env):
            with open(env, encoding="utf-8") as handle:
                if re.search(r"^LOGIN_NETWORK=", handle.read(), re.MULTILINE):
                    behind.append(stack)
    return behind


def sorted_by_key(dicts, key):
    """The dicts in the order of their value for `key`. Jinja's sort(attribute='homepage.name') would read the dot as a nested key.

    [{'homepage.name': 'Immich'}, {'homepage.name': 'Gitea'}] by 'homepage.name' gives Gitea's dict, then Immich's.
    """
    return sorted(dicts, key=lambda item: item[key])


def copyparty_volumes(folders, shared_dir):
    """copyparty_folders with every dir, access and root filled in: {name: {dir, access, root}}.

    The "*" entry is no folder: it gives its access in every folder (copyparty_everywhere), so it is left out.
    """
    volumes = {}
    for name, folder in folders.items():
        if name == "*":
            continue
        folder = folder or {}
        volumes[name] = {
            "dir": folder.get("dir") or f"{shared_dir}/{name}",
            "access": folder.get("access", {}),
            "root": folder.get("root", False),
        }
    return volumes


def copyparty_folder_vars(folders):
    """The .env name of each folder's host path: {name: variable}.

    photos gives COPYPARTY_FOLDER_PHOTOS_DIR, and myapp/photos gives COPYPARTY_FOLDER_MYAPP_PHOTOS_DIR.
    """
    names = {}
    for name in folders:
        names[name] = "COPYPARTY_FOLDER_" + re.sub("[^A-Z0-9]+", "_", name.upper()) + "_DIR"
    return names


def copyparty_parents(volumes):
    """The parents of nested folder names that are not folders themselves, with the logins of their children: {parent: [logins]}.

    Volumes myapp/photos (access bob) and myapp/trash (access ann) give {'myapp': ['bob', 'ann']}.
    """
    parents = {}
    for name, folder in volumes.items():
        parts = name.split("/")
        for depth in range(1, len(parts)):
            parent = "/".join(parts[:depth])
            if parent in volumes:
                continue
            logins = parents.setdefault(parent, [])
            for login in folder["access"]:
                if login not in logins:
                    logins.append(login)
    return parents


def app_secret(user):
    """The secret `user` (a login_list entry) gives an app that asks for one itself: {'password': x}, {'token': x}, or {}.

    A tinyauth_login entry gives none: only Tinyauth checks its password, since an app taking it would let it in without
    Tinyauth's two-factor code.
    """
    if user.get("tinyauth_login"):
        return {}
    if "password" in user:
        return {"password": user["password"]}
    return {"token": user["token"]} if "token" in user else {}


def copyparty_accounts(users, named):
    """Copyparty's password logins, [{'user', 'password'}]: each entry of `users` (login_list) whose name is in `named`
    and that has a password for it (app_secret)."""
    accounts = []
    for user in users:
        secret = app_secret(user)
        if user["user"] in named and "password" in secret:
            accounts.append({"user": user["user"], "password": secret["password"]})
    return accounts


def ntfy_logins(users, access):
    """ntfy's logins: each user `access` names, from `users` (login_list), with its password or token and its topics.

    users [{'user': 'me', 'password': 'x'}] and access {'me': {'*': 'rw'}} give [{'user': 'me', 'password': 'x',
    'access': {'*': 'rw'}}]. A name with no entry in users, or no secret for apps (app_secret), is left out; the ntfy
    stack's before.yml reports it.
    """
    logins = []
    for user in users:
        secret = app_secret(user)
        if user["user"] in access and secret:
            logins.append({"user": user["user"], "access": access[user["user"]], **secret})
    return logins


def copyparty_named_logins(everywhere, volumes, drives_access):
    """Every login Copyparty's settings name: those of the "*" entry and of each folder's and the drives' access.

    * (everyone) and @acct (every login) are no login and are left out.
    """
    names = list(everywhere)
    for folder in volumes.values():
        names += list(folder["access"])
    names += list(drives_access)
    return [name for name in dict.fromkeys(names) if name not in ("*", "@acct")]


def ntfy_access_problems(access, users):
    """What is wrong with ntfy_access, one sentence each; [] when nothing is.

    access is ntfy_access, {user: {topic: permission}}, and users is login_list. Each user needs an entry there with a
    password or token and no tinyauth_login (app_secret), and a token is "tk_" and 29 letters or digits, or ntfy refuses
    to start.
    """
    if not isinstance(access, dict) or not access:
        return ["it is not a mapping of at least one user"]
    entries = {user["user"]: user for user in users}
    problems = []
    for name, topics in access.items():
        user = entries.get(name)
        if user is None:
            problems.append(f"{name} is not in vault_users")
        elif user.get("tinyauth_login"):
            problems.append(f"{name} signs in on the login page (tinyauth_login), which ntfy cannot show: give the ntfy "
                            f"app a vault_users entry of its own, such as {name}-phone")
        elif not app_secret(user):
            problems.append(f"{name} has no password or token in vault_users")
        elif not re.fullmatch(r"tk_[A-Za-z0-9]{29}", str(user.get("token", "tk_" + "0" * 29))):
            problems.append(f'the token of {name} is not "tk_" and 29 letters or digits')
        if not isinstance(topics, dict) or not topics:
            problems.append(f"{name} lists no topics")
            continue
        for topic, permission in topics.items():
            if permission not in ("rw", "ro", "wo", "deny"):
                problems.append(f"{name} has {permission} on {topic}, not rw, ro, wo or deny")
    return problems


def ntfy_access_rules(logins):
    """ntfy's access rules, one "user:topic:permission" per topic of each login (ntfy's NTFY_AUTH_ACCESS).

    [{'user': 'me', 'access': {'*': 'rw'}}, {'user': 'hosts', 'access': {'*': 'wo'}}] gives ['me:*:rw', 'hosts:*:wo'].
    """
    return [f"{login['user']}:{topic}:{permission}" for login in logins for topic, permission in login["access"].items()]


def ntfy_tokens(logins):
    """ntfy's tokens, one "user:token" per login that has one (ntfy's NTFY_AUTH_TOKENS).

    [{'user': 'me', 'password': 'x'}, {'user': 'hosts', 'token': 'tk_a'}] gives ['hosts:tk_a'].
    """
    return [f"{login['user']}:{login['token']}" for login in logins if login.get("token")]


class FilterModule:
    """Tells Ansible the filters this file adds."""

    def filters(self):
        return {
            "mounts_by_role": mounts_by_role,
            "prefix_each": prefix_each,
            "oauth_providers": oauth_providers,
            "each_mapped_to": each_mapped_to,
            "data_mounts": data_mounts,
            "encrypted_pairs": encrypted_pairs,
            "stack_dirs": stack_dirs,
            "zones_of": zones_of,
            "names_outside": names_outside,
            "paths_outside": paths_outside,
            "dir_settings": dir_settings,
            "app_access": app_access,
            "access_not_lists": access_not_lists,
            "logins_matching": logins_matching,
            "apps_not_found": apps_not_found,
            "stacks_behind_login": stacks_behind_login,
            "stacks_without_login": stacks_without_login,
            "sorted_by_key": sorted_by_key,
            "copyparty_volumes": copyparty_volumes,
            "copyparty_accounts": copyparty_accounts,
            "login_list": login_list,
            "ntfy_logins": ntfy_logins,
            "copyparty_named_logins": copyparty_named_logins,
            "ntfy_access_problems": ntfy_access_problems,
            "ntfy_access_rules": ntfy_access_rules,
            "ntfy_tokens": ntfy_tokens,
            "copyparty_folder_vars": copyparty_folder_vars,
            "copyparty_parents": copyparty_parents,
        }
