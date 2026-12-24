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
    password or token and no tinyauth_login (app_secret), and lists at least one topic.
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
        if not isinstance(topics, dict) or not topics:
            problems.append(f"{name} lists no topics")
    return problems


class FilterModule:
    """Tells Ansible the filters this file adds."""

    def filters(self):
        return {
            "mounts_by_role": mounts_by_role,
            "prefix_each": prefix_each,
            "data_mounts": data_mounts,
            "encrypted_pairs": encrypted_pairs,
            "stack_dirs": stack_dirs,
            "zones_of": zones_of,
            "names_outside": names_outside,
            "paths_outside": paths_outside,
            "access_not_lists": access_not_lists,
            "logins_matching": logins_matching,
            "sorted_by_key": sorted_by_key,
            "copyparty_volumes": copyparty_volumes,
            "copyparty_accounts": copyparty_accounts,
            "login_list": login_list,
            "ntfy_logins": ntfy_logins,
            "copyparty_named_logins": copyparty_named_logins,
            "ntfy_access_problems": ntfy_access_problems,
            "copyparty_parents": copyparty_parents,
        }
