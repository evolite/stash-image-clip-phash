# Image Clip Phash

A [Stash](https://github.com/stashapp/stash) plugin that gives **image clips** (videos stored as images) the same perceptual hash Stash computes for scenes.

Stash's *Generate → Phashes* covers scenes, and *Generate → Image phashes* covers still images, but images whose file is a video are skipped. Without a phash, Stash's duplicate tools can't see those clips. This plugin computes the missing hashes with **Stash's own algorithm** and stores them as the file's normal `phash` fingerprint. From then on Stash's built-in features work for clips too:

- **Images → Filter → Duplicated → Phash**: lists clips that share a phash with another image.
- **Images → Filter → Phash distance**: finds clips similar to a given hash.
- Anything else that reads phashes, including other plugins.

## Same algorithm as Stash

`videophash.py` reimplements Stash's `pkg/hash/videophash` in plain Python plus ffmpeg:

1. Take 25 frames at 5% + i × 3.6% of the duration.
2. Scale each frame to 160 px wide.
3. Lay them out as a 5×5 contact sheet.
4. Compute a 64-bit pHash of the sheet, as goimagehash's `PerceptionHash` does: grayscale, 64×64 bilinear resize, 2-D DCT, top-left 8×8 block, one bit per coefficient above the median.

Checked against the phashes Stash itself generated for scenes, it gives **identical values**: 6 of 6 scenes matched bit for bit. The result was the same with ffmpeg 8.1 and 9.1. So the hashes behave exactly like Stash's scene phashes, with the same strengths and limits.

## Install

1. In Stash, open **Settings → Plugins → Available Plugins → Add Source**.
2. Add this source URL:

   ```
   https://evolite.github.io/stash-image-clip-phash/index.yml
   ```

3. Install **Image Clip Phash**.

Or install by hand: copy `clip_phash.py`, `videophash.py`, `stash.py` and `imageClipPhash.yml` into a folder in your plugins directory, for example `plugins/imageClipPhash/`. Then use **Reload plugins**.

It needs only what the official Stash Docker image already has: `python3` and `ffmpeg`. It has no pip dependencies.

## Use

- **Settings → Tasks → Plugin Tasks → Generate image clip phashes**: hashes every image clip that doesn't have a phash yet.
  - It takes about 5 seconds per clip per job, dominated by ffmpeg seeking, the same work Stash does for scenes.
  - You can stop it and start it again; finished clips are skipped.
- **New clips** are hashed automatically when a scan adds them (hook `Image.Create.Post`).

| Setting | Default | |
|---|---|---|
| Don't hash new image clips | off | Turn off the automatic hashing on scan |
| Parallel jobs | half the CPU cores | Clips hashed at the same time |

## Development

```bash
pip install pytest ruff pillow   # Pillow only for the reference test
pytest -q && ruff check .
```

The tests compare `videophash.py` with an independent Pillow implementation on generated clips, and run the plugin against a fake Stash.

## License

MIT
