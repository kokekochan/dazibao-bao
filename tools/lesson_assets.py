"""Reproduce the reviewed lessons offline. Never copy a book, model or private take."""
import hashlib
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "desktop/src"
APPROVED = ROOT / "tools/bao-readings/approved.json"


def reviewed_audio():
    # Use only approved sound files. Verify the complete set before writing it.
    times = json.loads(APPROVED.read_bytes())
    expected = {name: digest for t in times.values() for name, digest in t["files"].items()}
    clips = {}
    with zipfile.ZipFile(APPROVED.with_name("recordings.zip")) as archive:
        if sorted(archive.namelist()) != sorted(expected):
            raise ValueError("Unexpected or missing recording")
        for name, digest in expected.items():
            if not re.fullmatch(r"(?:g?q[0-9]{2}|u[0-9a-f]{4,6}[0-5])\.(?:m4a|opus)", name):
                raise ValueError(f"Unknown clip or format: {name}")
            clip = archive.read(name)
            if hashlib.sha256(clip).hexdigest() != digest:
                raise ValueError(f"Unapproved recording: {name}")
            clips[name] = clip
    return clips


def stage_daily(stage):
    subprocess.run(["node", "tools/check.mjs", "--check"], cwd=ROOT, check=True)
    clips = reviewed_audio()
    audio = stage / "audio"
    audio.mkdir()
    for name, clip in clips.items():
        (audio / name).write_bytes(clip)
    shutil.copyfile(APPROVED, audio / "lesson-times.json")
    # Only known application files enter the store webview. A developer may
    # have a separate, unreviewed recording session in desktop/src or audio.
    web = stage / "web"
    files = ["index.html", "card.css", "card.js", "ui.js"]
    files.extend("lesson/" + name for name in (
        "android.js", "bao.css", "bao.js", "bao/wardrobe.json", "characters.json", "lesson.css", "lesson.html",
        "lesson.js", "course.js", "course.css", "lessons.json", "meanings.json", "paper.svg", "say.js", "torn.js",
        "vendor/hanzi-writer.min.js"))
    wardrobe = json.loads((SRC / "lesson/bao/wardrobe.json").read_bytes())
    for item in wardrobe["outfits"]:
        ext = "svg" if "base" in item else "webp"
        files.append(f"lesson/bao/{item['id']}.{ext}")
    chars = json.loads((SRC / "lesson/characters.json").read_bytes())
    files.extend(f"lesson/strokes/{ch}.json" for ch in chars)
    files.extend(f"lesson/licenses/{name}.txt" for name in (
        "Apache-2.0", "Arphic", "Bao", "CC-BY-SA-4.0", "MIT", "Privacy", "Unicode"))
    for file in files:
        dest = web / file
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC / file, dest)
    shutil.copyfile(APPROVED, web / "lesson/times.json")
    subprocess.run(["node", "tools/check-content.mjs", "--lessons-only", "--audio-dir",
                    str(audio)], cwd=ROOT, check=True)
    return len(clips)
