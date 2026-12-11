"""A read-only view of the local restic repository: each job's last run, the snapshots, what changed between two,
a file search, browsing and downloading, the backup drive's free space, and the command that restores a file. It runs only `restic snapshots|ls|diff|find|dump --no-lock`, and the
repository is mounted read-only, so it can neither change nor lock a backup. Tinyauth in front of it is the login.
"""

import html
import json
import os
import re
import shlex
import shutil
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

STATUS_FILE = "/logs/status.json"
# The command that restores from this repository on the host, shown beside each file and folder (.env).
BACKUPS_RESTORE_COMMAND = os.environ.get("BACKUPS_RESTORE_COMMAND", "")
# The Tinyauth users who may use the page; Caddy's Tinyauth forwarder names the signed-in user in Remote-User.
BACKUPS_VIEWER_USERS = {name.strip() for name in os.environ.get("BACKUPS_VIEWER_USERS", "").split(",") if name.strip()}
SNAPSHOT_ID = re.compile(r"^[0-9a-f]{8,64}$")
PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Backups</title><link rel="stylesheet" href="/pico.min.css"></head><body><main class="container">
<nav><ul><li><a href="/"><strong>Backups</strong></a></li></ul><ul><li><form action="/find" role="search">
<input name="q" placeholder="Find a file, e.g. *.jpg or report" value="{query}"><input type="submit" value="Find"></form></li></ul></nav>
{body}</main></body></html>"""


def restic(*args):
    """Runs a read-only restic command and returns its stdout, or raises with restic's own error."""
    done = subprocess.run(["restic", "--no-lock", *args], capture_output=True, text=True, timeout=600)
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip() or f"restic exited {done.returncode}")
    return done.stdout


def json_lines(text):
    return [json.loads(line) for line in text.splitlines() if line.startswith("{")]


def esc(value):
    return html.escape(str(value))


def size(n):
    for unit in ["B", "KiB", "MiB", "GiB", "TiB"]:
        if abs(n) < 1024 or unit == "TiB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def snapshots():
    return sorted(json.loads(restic("snapshots", "--json")), key=lambda s: s["time"], reverse=True)


def status_page(_):
    try:
        with open(STATUS_FILE) as f:
            profiles = json.load(f).get("profiles", {})
    except (OSError, ValueError):
        profiles = {}
    rows = []
    for name, jobs in sorted(profiles.items()):
        for job, run in sorted(jobs.items()):
            state = "ok" if run.get("success") else f"<mark>failed</mark> {esc(run.get('error', ''))}"
            added = size(run["bytes_added"]) if "bytes_added" in run else ""
            rows.append(f"<tr><td>{esc(name)}</td><td>{esc(job)}</td><td>{esc(run.get('time', '')[:16].replace('T', ' '))}</td>"
                        f"<td>{state}</td><td>{esc(run['duration']) + ' s' if 'duration' in run else ''}</td><td>{added}</td></tr>")
    disk = shutil.disk_usage("/repo")
    used = round(disk.used / disk.total * 100)
    body = [f"<p>Backup drive: {size(disk.free)} free of {size(disk.total)} ({used}% used)"
            f"{'. <mark>Nearly full: the daily backup stops itself before the drive fills (docs/backups.md).</mark>' if used >= 90 else ''}</p>",
            "<h2>Last run of each job</h2><p>Times are the host's local time. A job missing here has never run.</p>",
            "<table><tr><th>Profile</th><th>Job</th><th>Last run</th><th>Result</th><th>Took</th><th>Added</th></tr>",
            *rows, "</table><h2>Snapshots in the local repository</h2><table>",
            "<tr><th>Taken</th><th>Paths</th><th>Files</th><th></th></tr>"]
    # A restic error (drive not mounted, wrong password file) replaces only this table: the job results above explain it.
    try:
        snaps = snapshots()
    except (RuntimeError, subprocess.TimeoutExpired) as error:
        return "".join(body) + f"</table><p><mark>{esc(error)}</mark></p>"
    for i, snap in enumerate(snaps):
        older = next((s for s in snaps[i + 1:] if s["paths"] == snap["paths"]), None)
        changes = f' · <a href="/diff?a={older["short_id"]}&b={snap["short_id"]}">what changed</a>' if older else ""
        files = snap.get("summary", {}).get("total_files_processed", "")
        body.append(f"<tr><td>{esc(snap['time'][:16].replace('T', ' '))}</td><td>{esc(', '.join(snap['paths']))}</td>"
                    f"<td>{esc(files)}</td><td><a href=\"/ls?snap={snap['short_id']}&path=/\">browse</a>{changes}</td></tr>")
    return "".join(body) + "</table>"


def ls_page(query):
    snap, path = query["snap"], query.get("path", "/")
    # Without --recursive, restic lists the folder itself and its direct children; the first line describes the snapshot.
    entries = [e for e in json_lines(restic("ls", "--json", snap, path)) if e.get("struct_type") == "node"]
    rows = []
    for entry in sorted(entries, key=lambda e: (e["type"] != "dir", e["path"])):
        if entry["path"].rstrip("/") == path.rstrip("/"):
            continue
        link = (f'/ls?snap={snap}&path={quote(entry["path"])}' if entry["type"] == "dir"
                else f'/dump?snap={snap}&path={quote(entry["path"])}')
        name = os.path.basename(entry["path"]) + ("/" if entry["type"] == "dir" else "")
        restore = f"<details><summary>restore</summary><code>{esc(restore_command(snap, entry['path']))}</code></details>"
        rows.append(f"<tr><td><a href=\"{link}\">{esc(name)}</a></td><td>{size(entry.get('size', 0)) if entry['type'] == 'file' else ''}</td>"
                    f"<td>{esc(entry.get('mtime', '')[:16].replace('T', ' '))}</td><td>{restore}</td></tr>")
    up = f'<a href="/ls?snap={snap}&path={quote(os.path.dirname(path.rstrip("/")) or "/")}">up</a> · ' if path != "/" else ""
    return (f"<h2>{esc(path)}</h2><p>{up}snapshot {esc(snap)}. A file name downloads the file. To put a file or folder back"
            f" in its place, run its restore command on the host (it replaces what is there).</p><table>{''.join(rows)}</table>")


def restore_command(snap, path):
    # --include reads [ ] * ? as a pattern: escaped, the name matches only itself.
    return f"{BACKUPS_RESTORE_COMMAND} {snap} --include {shlex.quote(re.sub(r'([][*?\\])', r'\\\1', path))} --target /"


def diff_page(query):
    a, b = query["a"], query["b"]
    lines = json_lines(restic("diff", "--json", a, b))
    changes = [line for line in lines if line.get("message_type") == "change"]
    words = {"+": "added", "-": "removed", "M": "changed", "T": "type changed", "U": "metadata changed", "?": "changed"}
    rows = "".join(f"<tr><td>{esc(words.get(c['modifier'][0], c['modifier']))}</td><td>{esc(c['path'])}</td></tr>" for c in changes[:5000])
    more = f"<p>Showing 5000 of {len(changes)}.</p>" if len(changes) > 5000 else ""
    return f"<h2>What changed from {esc(a)} to {esc(b)}</h2><p>{len(changes)} paths.</p>{more}<table>{rows}</table>"


def find_page(query):
    pattern = query.get("q", "").strip()
    if not pattern:
        return "<p>Type a name or pattern to find.</p>"
    rows = []
    for result in json.loads(restic("find", "--json", "--ignore-case", "--", pattern) or "[]"):
        snap = result["snapshot"][:8]
        for match in result.get("matches", [])[:200]:
            link = (f'/ls?snap={snap}&path={quote(match["path"])}' if match["type"] == "dir"
                    else f'/dump?snap={snap}&path={quote(match["path"])}')
            rows.append(f"<tr><td>{esc(snap)}</td><td><a href=\"{link}\">{esc(match['path'])}</a></td>"
                        f"<td>{esc(match.get('mtime', '')[:16].replace('T', ' '))}</td></tr>")
    return (f"<h2>Found {len(rows)} for {esc(pattern)}</h2><p>Patterns match the file name: <code>*.pdf</code>, <code>tax*</code>.</p>"
            f"<table><tr><th>Snapshot</th><th>Path</th><th>Modified</th></tr>{''.join(rows)}</table>")


PAGES = {"/": status_page, "/ls": ls_page, "/diff": diff_page, "/find": find_page}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Remote-User") not in BACKUPS_VIEWER_USERS:
            return self.send(403, "text/plain", b"Not a user of the backup viewer (app_users.backups).")
        url = urlparse(self.path)
        query = {key: values[0] for key, values in parse_qs(url.query).items()}
        try:
            for key in ("snap", "a", "b"):
                if key in query and not SNAPSHOT_ID.match(query[key]):
                    raise ValueError(f"not a snapshot ID: {query[key]}")
            if "path" in query and not query["path"].startswith("/"):
                raise ValueError("a path starts with /")
            if url.path == "/pico.min.css":
                with open("/app/pico.min.css", "rb") as f:
                    return self.send(200, "text/css", f.read())
            if url.path == "/dump":
                return self.dump(query["snap"], query["path"])
            page = PAGES.get(url.path)
            if page is None:
                body, status = "<p>No such page.</p>", 404
            else:
                body, status = page(query), 200
        except KeyError as error:
            body, status = f"<p><mark>Missing {esc(error)} in the request or in restic's output.</mark></p>", 400
        except (ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
            body, status = f"<p><mark>{esc(error)}</mark></p>", 400
        self.send(status, "text/html; charset=utf-8", PAGE.format(body=body, query=esc(query.get("q", ""))).encode())

    def dump(self, snap, path):
        """Streams one file from a snapshot. Nothing is sent until restic has produced data, so a failure shows as an error
        page; the size goes in Content-Length, so a browser marks a download cut short as failed."""
        nodes = [e for e in json_lines(restic("ls", "--json", snap, path)) if e.get("path") == path and e.get("type") == "file"]
        if not nodes:
            raise ValueError(f"{path} is not a file in snapshot {snap}.")
        proc = subprocess.Popen(["restic", "--no-lock", "dump", snap, path], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        first = proc.stdout.read(1 << 20)
        if not first and proc.wait() != 0:
            raise RuntimeError(proc.stderr.read().decode().strip() or f"restic exited {proc.returncode}")
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(nodes[0]["size"]))
        self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(os.path.basename(path))}")
        self.end_headers()
        self.wfile.write(first)
        while chunk := proc.stdout.read(1 << 20):
            self.wfile.write(chunk)
        proc.wait()

    def send(self, status, content_type, data):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    ThreadingHTTPServer(("", 8080), Handler).serve_forever()
