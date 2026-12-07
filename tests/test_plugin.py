import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import clip_phash


class FakeStash:
    def __init__(self, images, settings=None):
        self.images = {i["id"]: i for i in images}
        self.settings = settings or {}

    def __call__(self, query, variables):
        if "configuration { plugins }" in query:
            return {"configuration": {"plugins": {"imageClipPhash": self.settings}}}
        if "ffmpegPath" in query:
            return {"configuration": {"general": {"ffmpegPath": ""}}}
        if "findImages" in query:
            images = list(self.images.values())
            return {"findImages": {"count": len(images), "images": images}}
        if "findImage(" in query:
            return {"findImage": self.images.get(variables["id"])}
        if "fileSetFingerprints" in query:
            fp = variables["i"]["fingerprints"][0]
            for image in self.images.values():
                for f in image["visual_files"]:
                    if f.get("id") == variables["i"]["id"]:
                        f["fingerprint"] = fp["value"]
            return {"fileSetFingerprints": True}
        raise AssertionError(query)


def clip(image_id, phash=None, duration=30.0):
    return {
        "id": image_id,
        "visual_files": [
            {"id": f"f{image_id}", "path": f"/m/{image_id}.mp4", "duration": duration, "fingerprint": phash}
        ],
    }


STILL = {"id": "9", "visual_files": [{}]}  # ImageFile: the VideoFile fragment selects nothing


@pytest.fixture(autouse=True)
def fake_hash(monkeypatch):
    monkeypatch.setattr(clip_phash, "video_phash", lambda path, duration, ffmpeg: 0xABC)


def run(fake, **args):
    return clip_phash.run({"server_connection": {}, "args": args}, transport=fake)


def test_generate_only_missing():
    fake = FakeStash([clip("1"), clip("2", "00000000000000ff"), STILL])
    assert run(fake, mode="generate") == "Generated 1 image clip phashes (0 errors)"
    assert fake.images["1"]["visual_files"][0]["fingerprint"] == "0000000000000abc"
    assert fake.images["2"]["visual_files"][0]["fingerprint"] == "00000000000000ff"


def test_hook_hashes_new_clip():
    fake = FakeStash([clip("1")])
    assert run(fake, hookContext={"id": 1}) == "Generated phash for image 1"
    assert fake.images["1"]["visual_files"][0]["fingerprint"] == "0000000000000abc"


def test_hook_skips_stills_and_setting():
    assert run(FakeStash([STILL]), hookContext={"id": 9}) == "Not an image clip, or already hashed"
    fake = FakeStash([clip("1")], settings={"skipNewImages": True})
    assert run(fake, hookContext={"id": 1}) == "Hashing new image clips is off"


def test_unknown_mode():
    with pytest.raises(ValueError):
        run(FakeStash([]), mode="nope")
