"""What the deploy reads from the stacks' compose files, and the .env values it writes for them.

`docker compose config` does the reading (roles/stacks/tasks/read_compose.yml), on your computer: it merges a stack's files
and fills in the ${...} the way Compose does on the host. The result, stack_compose, is {stack: its configuration}; the
functions below take one stack's configuration, or all of them, and pick something out: the folders it mounts, its web names,
its login networks. Each function is one filter, as in worked_out.py.
"""

import glob
import os
import re
import subprocess

import yaml
from ansible.errors import AnsibleFilterError

LOGIN_SNIPPET = "tinyauth_forwarder"
# Mounting one of these is access to the system, not a place an app keeps data.
# The two files in /etc are the clock's, which an app's own example often mounts without :ro.
SYSTEM_FOLDERS = ("/dev", "/run", "/var/run", "/sys", "/proc", "/etc/localtime", "/etc/timezone")


def compose_files(stack_dir, owner_dir, host):
    """The compose files of one stack in the order Compose merges them, as [{name (on the host), src}].

    compose.yml, then compose.lists.yml (the part a deploy writes from your lists, for a stack that has a
    compose.lists.yml.j2), then your compose.override.yml, then your compose.<host>.yml. A later file wins.
    """
    wanted = [
        ("compose.yml", f"{stack_dir}/compose.yml"),
        ("compose.lists.yml", f"{stack_dir}/compose.lists.yml.j2"),
        ("compose.override.yml", f"{owner_dir}/compose.override.yml"),
        (f"compose.{host}.yml", f"{owner_dir}/compose.{host}.yml"),
    ]
    return [{"name": name, "src": src} for name, src in wanted if name == "compose.yml" or os.path.isfile(src)]


def misplaced_compose_files(shipped_dir, owner_dir, hosts):
    """The compose*.yml files a deploy would ignore without a word, one sentence each; [] when there are none.

    In a shipped stack's folder and in one of yours, compose.yml is read. Your compose.override.yml and compose.<host>.yml
    are read from owner_dir, for a shipped stack and for one of yours.
    """
    problems = []
    for path in sorted(glob.glob(f"{shipped_dir}/*/compose*.y*ml") + glob.glob(f"{owner_dir}/*/compose*.y*ml")):
        folder, name = os.path.split(path)
        stack = os.path.basename(folder)
        shipped = os.path.isdir(f"{shipped_dir}/{stack}")
        yours = os.path.normpath(os.path.dirname(folder)) == os.path.normpath(owner_dir)
        path = os.path.normpath(path)
        if name == "compose.yml":
            if yours and shipped:
                problems.append(f"{path}: {stack} is a shipped stack, whose compose.yml is {os.path.normpath(shipped_dir)}/{stack}/compose.yml. "
                                "Change that one, or keep only your changes, in a compose.override.yml")
        elif not yours:
            problems.append(f"{path}: beside a shipped stack only compose.yml is read. Put this file in config/stacks/{stack}/")
        elif name not in ["compose.override.yml", *(f"compose.{host}.yml" for host in hosts)]:
            problems.append(f"{path}: the name must be compose.yml, compose.override.yml or compose.<host>.yml, with a host of the "
                            f"inventory ({', '.join(hosts)}). Give a file your compose.yml extends or includes another name")
        elif not shipped and not os.path.isfile(f"{folder}/compose.yml"):
            problems.append(f"{path}: there is no stack named {stack}, shipped or with a compose.yml of its own")
    return problems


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


def compose_config(files, stack, folder, shared, secrets, lists=""):
    """What Compose makes of one stack's `files` (compose_files): its configuration as a dict.

    `folder` is the stack's folder on the host, which ./ paths are in; `shared` and `secrets` are the two halves of its .env.
    Compose gets the word "secret" for each secret, so none is in the result. `lists` is the text of compose.lists.yml.
    A variable nothing sets, or a file Compose does not accept, stops the deploy with the reason.
    """
    where = os.path.abspath(os.path.dirname(files[0]["src"]))
    if not os.path.isfile(files[0]["src"]):
        raise AnsibleFilterError(f"`stacks` names {stack}, but there is no {os.path.normpath(files[0]['src'])} "
                                 "(a file named docker-compose.yml or compose.yaml must be renamed to compose.yml).")
    for name in (".env", ".env.j2"):
        if os.path.exists(f"{where}/{name}"):
            raise AnsibleFilterError(f"{os.path.normpath(where)}/{name} would do nothing: the deploy writes the .env itself. Write plain "
                                     "values in compose.yml and secrets in the vault (docs/extending.md#what-a-compose-file-can-use).")
    # Not your shell's environment, which Compose would let win over .env; Docker needs these three to find its plugins.
    env = {name: os.environ[name] for name in ("PATH", "HOME", "DOCKER_CONFIG") if name in os.environ}
    env.update({name: str(value) for name, value in shared.items()})
    env.update({name: "secret" for name in secrets})
    env["FILES_CHECKSUM"] = "checksum"   # known once the files are on the host (roles/stacks/tasks/stack.yml)

    command = ["docker", "compose", "--project-directory", where, "--env-file", os.devnull, "--profile", "*"]
    for file in files:
        command += ["-f", "-" if file["name"] == "compose.lists.yml" else file["src"]]
    command += ["config", "--no-env-resolution"]   # do not look for the files `env_file:` names: they are on the host
    try:
        done = subprocess.run(command, env=env, input=lists, capture_output=True, text=True, check=False)
    except FileNotFoundError as missing:
        raise AnsibleFilterError("The deploy reads the stacks with `docker compose`, which is not installed on this computer "
                                 "(docs/setup.md#1-install-the-tools-on-the-laptop).") from missing

    unset = re.findall(r'\\?"(\w+)\\?" variable is not set', done.stderr) + re.findall(r"required variable (\w+) is missing", done.stderr)
    if unset:
        raise AnsibleFilterError(f"{stack}: " + " ".join(_why_unset(name, stack) for name in dict.fromkeys(unset))
                                 + f" The files: {', '.join(os.path.normpath(file['src']) for file in files)}.")
    if done.returncode != 0:
        raise AnsibleFilterError(f"Compose does not accept the {stack} stack ({os.path.normpath(where)}): {done.stderr.strip()}")
    config = _single_dollars(yaml.safe_load(done.stdout))
    # Compose read ./data, and any file it extends or includes, in the folder here. On the host ./data is in `folder`.
    here, there = os.path.dirname(where) + "/", os.path.dirname(folder) + "/"
    for service in config["services"].values():
        for volume in service.get("volumes", []):
            if volume["type"] == "bind" and volume["source"].startswith(here):
                volume["source"] = there + volume["source"][len(here):]
    return config


def _why_unset(name, stack):
    """What to do about ${name}, which no line of the stack's .env sets."""
    if name in ("FAST", "PRIMARY"):
        return f"${{{name}}} is the drive with the role {name.lower()}, and no entry in this host's `drives` has it (docs/drives.md)."
    prefix = stack.replace("-", "_").upper()
    if name.startswith(f"{prefix}_ALERT_"):
        return f"${{{name}}} comes from the setting {prefix.lower()}_alert_to, which is not set (docs/alerts.md)."
    if name.startswith(f"{prefix}_"):
        return f"${{{name}}} is a secret: add vault_{name.lower()} to the vault (just edit vault), with a value."
    return (f"${{{name}}} is not one of the names a compose file can use (docs/extending.md#what-a-compose-file-can-use). Write a "
            f"plain value in its place, put a secret in the vault as vault_{prefix.lower()}_<what> and write "
            f"${{{prefix}_<WHAT>}}, or write $$ for a real dollar sign.")


def _single_dollars(value):
    """Compose prints a literal $ as $$; this undoes it, all the way down."""
    if isinstance(value, dict):
        return {key: _single_dollars(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_single_dollars(item) for item in value]
    return value.replace("$$", "$") if isinstance(value, str) else value


def _inside(path, folder):
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def _mounts(config, service, docker_root):
    """The folders on the host one service mounts: [{target (in the container), dir (on the host), writable}]."""
    mounts = []
    for volume in config["services"][service].get("volumes", []):
        if volume["type"] == "bind":
            directory = volume["source"]
        elif volume["type"] == "volume":
            # A named volume; one with no name gets a long random one from Docker.
            name = config.get("volumes", {}).get(volume.get("source"), {}).get("name", "<unnamed>")
            directory = f"{docker_root}/volumes/{name}/_data"
        else:
            continue
        mounts.append({"target": volume["target"].rstrip("/"), "dir": directory.rstrip("/") or "/",
                       "writable": not volume.get("read_only", False)})
    return mounts


def host_path(config, service, path, docker_root="/var/lib/docker"):
    """Where `path` in a service's container is on the host: with gitea's data on /mnt/fast/gitea:/data, /data/ssh is /mnt/fast/gitea/ssh."""
    path = path.rstrip("/")
    holding = [mount for mount in _mounts(config, service, docker_root) if _inside(path, mount["target"])]
    if not holding:
        raise AnsibleFilterError(f"{config['name']}: the service {service} mounts nothing at {path}, which the deploy or its "
                                 "x-not-backed-up list names. Mount a folder there, or take the line away.")
    mount = max(holding, key=lambda found: len(found["target"]))
    return mount["dir"] + path[len(mount["target"]):]


def left_out_dirs(config, docker_root="/var/lib/docker"):
    """The folders on the host that a stack's x-not-backed-up lists name (paths in the container, under a service)."""
    return [host_path(config, service, path, docker_root)
            for service, settings in config["services"].items() for path in settings.get("x-not-backed-up", [])]


def data_dirs(config, docker_root="/var/lib/docker"):
    """The folders on the host where a stack's containers can write, less the system's and those left_out_dirs names."""
    left_out = left_out_dirs(config, docker_root)
    dirs = [mount["dir"] for service in config["services"] for mount in _mounts(config, service, docker_root)
            if mount["writable"] and not any(_inside(mount["dir"], folder) for folder in SYSTEM_FOLDERS)
            and not any(_inside(mount["dir"], folder) for folder in left_out)]
    return list(dict.fromkeys(dirs))


def databases_without_dump(stack_compose, stack_dirs):
    """The stacks that run a Postgres, MySQL or MariaDB image and have no dump.sh in their folder."""
    database = re.compile(r"(^|/)(postgres|postgresql|postgis|pgvector|mysql|mysql-server|mariadb)([:@]|$)")
    return [stack for stack, config in stack_compose.items() if not os.path.isfile(f"{stack_dirs[stack]}/dump.sh")
            and any(database.search(service.get("image", "")) for service in config["services"].values())]


def _sites(config):
    """A stack's Caddy sites, from its labels: [{service, names, login}]. login: the site asks Tinyauth first.

    `caddy: git.example.com` is one site; caddy_0 and caddy_1 are two on one service.
    """
    sites = []
    for service, settings in config["services"].items():
        labels = settings.get("labels", {})
        for label, value in labels.items():
            if re.fullmatch(r"caddy(_\d+)?", label) and value:
                sites.append({"service": service, "names": re.split(r"[\s,]+", value.strip()),
                              "login": LOGIN_SNIPPET in str(labels.get(f"{label}.import", ""))})
    return sites


def login_sites(config):
    """The web names of a stack that are behind the Tinyauth login, as its compose files write them."""
    return [name for site in _sites(config) if site["login"] for name in site["names"]]


def stacks_behind_login(stack_compose):
    """The stacks with at least one web name behind the login."""
    return [stack for stack, config in stack_compose.items() if login_sites(config)]


def login_networks(stack_compose):
    """The networks named login-*, which each stack behind the login shares with Caddy alone."""
    names = [network.get("name", "") for config in stack_compose.values() for network in config.get("networks", {}).values()]
    return sorted({name for name in names if name.startswith("login-")})


def _port_numbers(ports):
    """The numbers in a list of ports and ranges: [2222, "25565-25567"] is {2222, 25565, 25566, 25567}."""
    ranges = [str(port).split("-") for port in ports]
    return {number for ends in ranges for number in range(int(ends[0]), int(ends[-1]) + 1)}


def _open_ports(service):
    """The ports a service opens to the network, less those its x-open-ports allows. One on 127.0.0.1 is open to the host alone."""
    published = [port.get("published") or port["target"] for port in service.get("ports", [])
                 if not port.get("host_ip", "").startswith(("127.", "::1"))]
    return sorted(_port_numbers(published) - _port_numbers(service.get("x-open-ports", [])))


def _bad_open_ports(service):
    """Whether a service's x-open-ports is not a list of ports and ranges, such as [2222, "25565-25567"]."""
    ports = service.get("x-open-ports", [])
    return not isinstance(ports, list) or not all(re.fullmatch(r"\d+(-\d+)?", str(port)) for port in ports)


def _same_address(one, other):
    """Whether two published ports with these host_ip values meet: a port with none is on every address of the host."""
    every = (None, "0.0.0.0")
    return one == other or one in every or other in every


def web_name(address):
    """The bare name in an address: https://git.example.com:8443/x is git.example.com."""
    return re.sub(r"[:/].*$", "", re.sub(r"^https?://", "", address))


def access_rules(users, app_users, stack_compose, caddy_sites, private_domain, named_by_app):
    """Tinyauth's rules, one per web name behind the login: [{domain, users, emails}] (docs/login.md#decide-who-may-open-an-app).

    The names are those of each stack (login_sites), each caddy_sites address behind the login, and <app>.<private domain> for
    any other app in app_users (one you run by hand or in Dockge). A name opens to the people app_users lists under "*", under
    its stack's name and under its address, and to the people named_by_app gives the stack: {'copyparty': [...]}.
    """
    apps_of = {}   # {web name: the app_users keys that decide it}
    for stack, config in stack_compose.items():
        for name in login_sites(config):
            apps_of.setdefault(web_name(name), []).append(stack)
    for address, site in caddy_sites.items():
        if (site or {}).get("import") == LOGIN_SNIPPET:
            apps_of.setdefault(web_name(address), []).append(address)
    for app in app_users:
        if app != "*" and app not in stack_compose and app not in caddy_sites:
            apps_of.setdefault(f"{app}.{private_domain}", []).append(app)

    rules = []
    for domain, apps in apps_of.items():
        allowed = []
        for app in ["*", *apps]:
            # A value that is not a list is reported by stacks/tinyauth/check.yml.
            allowed += app_users[app] if isinstance(app_users.get(app), list) else []
            allowed += named_by_app.get(app, [])
        people = [user for user in users if user["user"] in allowed]
        rules.append({"domain": domain, "users": [user["user"] for user in people],
                      "emails": [user["email"] for user in people if user.get("email")]})
    return rules


def compose_problems(stack_compose, stacks_dir, has_private_names, docker_root="/var/lib/docker"):
    """What would go wrong with this host's stacks without an error from Docker, one sentence each; [] when nothing."""
    problems = []
    has_login = "caddy" in stack_compose and "tinyauth" in stack_compose and has_private_names
    published = []   # (stack, address, port, protocol) of each port read so far
    for stack, config in stack_compose.items():
        folder = f"{stacks_dir}/{stack}"
        for directory in data_dirs(config, docker_root):
            if _inside(directory, folder):
                problems.append(f"{stack} keeps data in {directory}, which goes when the stack is removed and is not backed up: write "
                                f"${{FAST}}/appdata/{stack} (or ${{PRIMARY}}/appdata/{stack}) in its place, or name the path in the "
                                "container under x-not-backed-up if it can be made again")
        if login_sites(config) and not has_login:
            problems.append(f"{stack} is behind the login, which needs caddy and tinyauth in `stacks` and a private_domain")
        for name, settings in config["services"].items():
            if _bad_open_ports(settings):
                problems.append(f"{stack}: x-open-ports of {name} must be a list of port numbers, such as [2222] or [\"25565-25575\"], "
                                f"without /tcp or /udp: {settings['x-open-ports']}")
            elif login_sites(config) and _open_ports(settings):
                problems.append(f"{stack} is behind the login, but {name} publishes a port that skips it: {_open_ports(settings)}. Take it out "
                                "of ports, or allow one that is meant to be open with x-open-ports (docs/extending.md#choose-how-people-sign-in)")
            for port in settings.get("ports", []):
                number, address, protocol = port.get("published"), port.get("host_ip"), port["protocol"]
                holders = [other for other, its_address, *its_port in published
                           if other != stack and its_port == [number, protocol] and _same_address(address, its_address)]
                if number and holders:
                    problems.append(f"{holders[0]} and {stack} both publish port {number} on the host: change the left number in one")
                published.append((stack, address, number, protocol))
            if any(os.path.basename(file["path"] if isinstance(file, dict) else file) == ".env" for file in settings.get("env_file") or []):
                problems.append(f"{stack}: {name} reads .env with `env_file:`, which holds only the names its compose files use as "
                                "${...}. Take that line out and write each variable under environment")
        for site in _sites(config) if "caddy" in stack_compose else []:
            service = config["services"][site["service"]]
            names = [config["networks"][network].get("name", "") for network in service.get("networks") or {}]
            reached = any(name in ("stacks", "tinyauth-apps") or name.startswith("login-") for name in names)
            if not reached and "network_mode" not in service:
                problems.append(f"{stack} asks for the web name {site['names'][0]}, but {site['service']} is on no network Caddy joins: "
                                f"put it on login-{stack} (behind the login) or stacks (its own login)")
        if not has_private_names:
            for name, settings in config["services"].items():
                for setting, value in (settings.get("environment") or {}).items():
                    if ".localhost" in str(value):
                        problems.append(f"{stack} gets {setting}={value}, because this host has no private names (they need caddy in `stacks` and a private_domain): give {name} the "
                                        f"address people use in config/stacks/{stack}/compose.<host>.yml")
    return problems


class FilterModule:
    """Tells Ansible the filters this file adds."""

    def filters(self):
        return {
            "compose_files": compose_files,
            "misplaced_compose_files": misplaced_compose_files,
            "folders_in": folders_in,
            "stack_secrets": stack_secrets,
            "names_used": names_used,
            "alert_env": alert_env,
            "env_value": env_value,
            "compose_config": compose_config,
            "host_path": host_path,
            "left_out_dirs": left_out_dirs,
            "data_dirs": data_dirs,
            "databases_without_dump": databases_without_dump,
            "login_sites": login_sites,
            "stacks_behind_login": stacks_behind_login,
            "login_networks": login_networks,
            "web_name": web_name,
            "access_rules": access_rules,
            "compose_problems": compose_problems,
        }
