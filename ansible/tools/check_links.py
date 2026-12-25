#!/usr/bin/env python3
"""Fails when a `file.md#anchor` reference, in any doc, comment or message, names a heading or file that does not exist,
or a `docs/<name>.md` mention names a file that is not there.

    python3 tools/check_links.py

Anchors follow GitHub's rule: the heading in lower case, punctuation removed, spaces turned into dashes.
Standard library only.
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
SKIP = {".git", ".ansible", ".playwright-mcp", "scratch"}
SUFFIXES = {".md", ".yml", ".j2", ".py", ".example", ".html", ".sh"}


def slug(heading):
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def headings_of(text):
    """The headings of a Markdown file, skipping `# comment` lines inside code fences."""
    found = set()
    in_fence = False
    for line in text.splitlines():
        if line.startswith("```"):
            in_fence = not in_fence
        elif not in_fence and re.match(r"#{1,6} ", line):
            found.add(slug(line.lstrip("#")))
    return found


def files():
    return [p for p in REPO.rglob("*") if p.is_file() and p.suffix in SUFFIXES and not SKIP & set(p.relative_to(REPO).parts)]


def main():
    headings = {}
    for path in files():
        if path.suffix == ".md":
            headings[path] = headings_of(path.read_text())
    problems = []
    for path in files():
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        for match in re.finditer(r"([\w./-]*?(\w[\w-]*\.md))#([\w-]+)", text):
            ref, name, anchor = match.group(1), match.group(2), match.group(3)
            if name == "file.md":   # the example in this docstring
                continue
            if "/" in ref:
                # A path: from the file that names it, the repo root, or ansible/ (code comments say stacks/<name>/...).
                found = [(base / ref).resolve() for base in (path.parent, REPO, REPO / "ansible")]
                targets = [headings[f] for f in found if f in headings][:1]
                name = ref
            else:
                targets = [h for p, h in headings.items() if p.name == name]
            if not targets:
                problems.append(f"{path.relative_to(REPO)}: {name} (in {name}#{anchor}) does not exist")
            elif not any(anchor in h for h in targets):
                problems.append(f"{path.relative_to(REPO)}: {name}#{anchor} is not a heading")
        # A mention of a doc by path, linked or not, must name a file in docs/.
        for match in re.finditer(r"\bdocs/([\w-]+\.md)\b", text):
            if not (REPO / "docs" / match.group(1)).exists():
                problems.append(f"{path.relative_to(REPO)}: docs/{match.group(1)} does not exist")
        if path.suffix == ".md":
            for match in re.finditer(r"\]\(([^)#\s:]+\.md)[)#]", text):
                if not (path.parent / match.group(1)).exists():
                    problems.append(f"{path.relative_to(REPO)}: {match.group(1)} does not exist")
            for match in re.finditer(r"\]\(#([\w-]+)\)", text):
                if match.group(1) not in headings[path]:
                    problems.append(f"{path.relative_to(REPO)}: #{match.group(1)} is not a heading")
    for problem in problems:
        print(f"ERROR: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
