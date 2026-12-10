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


def app_access(users, app_users, stacks, caddy_sites, private_domains):
    """Who may open each app: {app: [user names]} (docs/login.md#decide-who-may-open-an-app).

    The apps are every stack of the host, every app named in app_users or in a user's `apps`, and every caddy_sites
    address behind the login. A user may open an app when their own `apps` has it (no `apps`: every app) and app_users
    lists either no one for it or that user.
    """
    apps = list(stacks) + list(app_users)
    for user in users:
        apps += user.get("apps", [])

    # A site that is an app's own name (http://dockge.<first private domain>) is that app: one domain, one rule.
    first_domain = private_domains[0] if private_domains else ""
    own_names = [f"{app}.{first_domain}" for app in apps]
    for address, site in caddy_sites.items():
        behind_login = (site or {}).get("import") == "tinyauth_forwarder"
        if behind_login and re.sub("^https?://", "", address) not in own_names:
            apps.append(address)

    access = {}
    for app in apps:
        access[app] = []
        for user in users:
            in_own_apps = "apps" not in user or app in user["apps"]
            in_app_users = app not in app_users or user["name"] in app_users[app]
            if in_own_apps and in_app_users:
                access[app].append(user["name"])
    return access


def copyparty_volumes(folders, shared_dir):
    """copyparty_folders with every dir, access and root filled in: {name: {dir, access, root}}."""
    volumes = {}
    for name, folder in folders.items():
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


class FilterModule:
    """Tells Ansible the filters this file adds."""

    def filters(self):
        return {
            "mounts_by_role": mounts_by_role,
            "data_mounts": data_mounts,
            "encrypted_pairs": encrypted_pairs,
            "stack_dirs": stack_dirs,
            "zones_of": zones_of,
            "paths_outside": paths_outside,
            "dir_settings": dir_settings,
            "app_access": app_access,
            "copyparty_volumes": copyparty_volumes,
            "copyparty_folder_vars": copyparty_folder_vars,
            "copyparty_parents": copyparty_parents,
        }
