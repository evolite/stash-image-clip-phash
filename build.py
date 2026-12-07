"""Build the Stash plugin source: dist/imageClipPhash.zip and dist/index.yml.

python build.py [out_dir]     # default: dist/
"""

from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import re
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent
PLUGIN_ID = "imageClipPhash"
FILES = ["clip_phash.py", "videophash.py", "stash.py", f"{PLUGIN_ID}.yml", "LICENSE"]


def main() -> int:
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "dist")
    out.mkdir(parents=True, exist_ok=True)
    manifest = (ROOT / f"{PLUGIN_ID}.yml").read_text()
    name = re.search(r"(?m)^name: (.+)$", manifest).group(1)
    version = re.search(r"(?m)^version: (.+)$", manifest).group(1)
    description = " ".join(re.search(r"(?ms)^description: >-\n(.*?)^\S", manifest).group(1).split())

    archive = out / f"{PLUGIN_ID}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in FILES:
            zf.write(ROOT / file, file)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    (out / "index.yml").write_text(
        f"- id: {PLUGIN_ID}\n"
        f"  name: {name}\n"
        f"  metadata:\n"
        f"    description: {json.dumps(description)}\n"  # JSON strings are valid YAML
        f"  version: {version}\n"
        f'  date: "{now}"\n'
        f"  path: {archive.name}\n"
        f"  sha256: {digest}\n"
    )
    print(f"{archive} ({version}) and {out / 'index.yml'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
