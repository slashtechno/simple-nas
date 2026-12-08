#!/usr/bin/env python3
"""Check that every image the stacks pin has arm64 and amd64 builds.

The images are the `image:` lines and `*_IMAGE:` build args of each stack's compose.yml (or compose.yml.j2), and the
`FROM` lines of its Dockerfile, in ansible/stacks and config/stacks. A name with no tag (an image a stack builds, such
as myapp-hub) and a reference made of variables are skipped.

Needs the docker CLI and network access, so it is not part of `just check`: run `just platforms`
after changing a version. Standard library only.
"""
import re
import subprocess
import sys
from pathlib import Path

ANSIBLE = Path(__file__).resolve().parent.parent
FOLDERS = [ANSIBLE / "stacks", ANSIBLE.parent / "config/stacks"]
WANTED = {"arm64", "amd64"}

images = {}
for folder in FOLDERS:
    for path in sorted(folder.glob("*/compose.yml")) + sorted(folder.glob("*/compose.yml.j2")) + sorted(folder.glob("*/Dockerfile")):
        text = path.read_text()
        found = re.findall(r"^\s*(?:image|[A-Z_]+_IMAGE): *\"?([^\"\s#]+)", text, re.M)
        found += re.findall(r"^FROM +([^\s]+)", text, re.M)
        for image in found:
            if "$" in image or "{" in image or (":" not in image and "@" not in image):
                continue
            images.setdefault(image, f"{path.parent.name}/{path.name}")

failed = False
for image, where in sorted(images.items()):
    # docker rejects a reference with both a tag and a digest; the digest alone names the image.
    reference = re.sub(r":[^:/@]+@", "@", image)
    result = subprocess.run(["docker", "manifest", "inspect", reference], capture_output=True, text=True)
    found = set(re.findall(r'"architecture": *"(\w+)"', result.stdout))
    missing = WANTED - found
    if result.returncode != 0:
        print(f"ERROR   {where}: {image}: {result.stderr.strip()}")
    elif missing:
        print(f"MISSING {where}: {image} lacks {sorted(missing)}")
    else:
        print(f"ok      {where}: {image}")
    failed = failed or result.returncode != 0 or bool(missing)
sys.exit(1 if failed else 0)
