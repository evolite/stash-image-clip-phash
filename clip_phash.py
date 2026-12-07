"""Image Clip Phash: give video-backed images ("image clips") the same perceptual hash
Stash computes for scenes, so Stash's own phash tools work for them: the
"Duplicated: phash" and "phash distance" filters in the image list.

Stash generates phashes for scenes and still images, but skips images whose file is a
video. This plugin fills that gap with Stash's own algorithm (see videophash.py) and
stores the result as the file's native "phash" fingerprint.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import stash as st
from videophash import video_phash

PLUGIN_ID = "imageClipPhash"
CLIP_FIELDS = 'id visual_files { ... on VideoFile { id path duration fingerprint(type: "phash") } }'
FIND_IMAGES = (
    f"query I($filter: FindFilterType) {{ findImages(filter: $filter) {{ count images {{ {CLIP_FIELDS} }} }} }}"
)
FIND_IMAGE = f"query I($id: ID!) {{ findImage(id: $id) {{ {CLIP_FIELDS} }} }}"


def _clip_file(image: dict | None) -> dict | None:
    """The image's video file, if it is an image clip (still images have no duration)."""
    for file in (image or {}).get("visual_files") or []:
        if file.get("duration"):
            return file
    return None


def _hash(file: dict, ffmpeg: str) -> str:
    return f"{video_phash(file['path'], file['duration'], ffmpeg):016x}"


def generate(stash: st.Stash, settings: dict) -> str:
    """Phash every image clip that doesn't have one yet. Safe to stop and rerun."""
    ffmpeg = stash.ffmpeg_path()
    todo = [
        f
        for f in map(_clip_file, stash.paged(FIND_IMAGES, {}, ("findImages", "images")))
        if f and not f.get("fingerprint")
    ]
    workers = int(settings.get("workers") or max(1, (os.cpu_count() or 2) // 2))
    st.info(f"Generating phashes for {len(todo)} image clips with {workers} workers")

    def work(file: dict) -> tuple[dict, str | None, Exception | None]:
        try:
            return file, _hash(file, ffmpeg), None
        except (OSError, ValueError, IndexError, subprocess.SubprocessError) as e:
            return file, None, e

    errors = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for done, (file, phash, err) in enumerate(pool.map(work, todo), 1):
            if phash is None:
                errors += 1
                st.warning(f"Could not hash {file['path']}: {err}")
            else:
                stash.set_fingerprint(file["id"], "phash", phash)
            if done % 10 == 0 or done == len(todo):
                st.progress(done / len(todo))
    return f"Generated {len(todo) - errors} image clip phashes ({errors} errors)"


def on_new_image(stash: st.Stash, settings: dict, image_id: str) -> str:
    if settings.get("skipNewImages"):
        return "Hashing new image clips is off"
    file = _clip_file(stash.call(FIND_IMAGE, {"id": image_id})["findImage"])
    if not file or file.get("fingerprint"):
        return "Not an image clip, or already hashed"
    stash.set_fingerprint(file["id"], "phash", _hash(file, stash.ffmpeg_path()))
    return f"Generated phash for image {image_id}"


def run(plugin_input: dict, transport: st.Transport | None = None) -> str:
    stash = st.Stash(transport or st.http_transport(plugin_input["server_connection"]))
    settings = stash.plugin_settings(PLUGIN_ID)
    args = plugin_input.get("args") or {}
    if args.get("hookContext"):
        return on_new_image(stash, settings, str(args["hookContext"]["id"]))
    if args.get("mode") == "generate":
        return generate(stash, settings)
    raise ValueError(f"unknown mode {args.get('mode')!r}")


def main() -> None:
    try:
        output = {"output": run(json.load(sys.stdin))}
        st.info(output["output"])
    except Exception as e:  # report any failure to Stash instead of a traceback
        st.error(f"{type(e).__name__}: {e}")
        output = {"error": f"{type(e).__name__}: {e}"}
    print(json.dumps(output))


if __name__ == "__main__":
    main()
