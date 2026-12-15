"""Check the exact local lessons, audio and allowed files in a built APK or AAB."""
import argparse
import json
import sys
import zipfile
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("package", type=Path)
parser.add_argument("--store", action="store_true", help="Reject any private assets or unexpected files.")
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
stage = root / (".cache/store" if args.store else ".cache/internal")
src = stage / "web"
audio = stage / "audio"
lesson = src / "lesson"
files = {src / "ui.js", lesson / "times.json", lesson / "bao/wardrobe.json"}
files.update(p for p in lesson.rglob("*") if p.is_file())
lines = json.loads((lesson / "lessons.json").read_bytes())
ids = {t["audio"] for line in lines.values() for t in line}
ids.update(lines)
ids.update("g" + key for key in lines)
if args.store:
    if (lesson / "course.json").exists() or len(ids) != 224:
        sys.exit("Unexpected private course data in the store build tree")
else:
    course = json.loads((lesson / "course.json").read_bytes())
    if len(course["cards"]) != 1604 or len(course["chapters"]) != 33:
        sys.exit("Incomplete internal course")
    ids.update(r["audio"] for readings in course["cards"].values() for r in readings)

with zipfile.ZipFile(args.package, metadata_encoding="utf-8") as apk:
    bundle = "BundleConfig.pb" in apk.namelist()
    prefix = "base/assets/" if bundle else "assets/"
    if len(set(apk.namelist())) != len(apk.namelist()):
        sys.exit("Duplicate file in package")
    packaged = json.loads(apk.read(prefix + "quotes.json"))
    if packaged != json.loads((root / "quotes/quotes.json").read_bytes()):
        sys.exit("The packaged quotations or languages differ from the source")
    expected = {prefix + "quotes.json"}
    for path in files:
        name = prefix + path.relative_to(src).as_posix()
        if apk.read(name) != path.read_bytes():
            sys.exit(f"Stale lesson asset: {name}")
        expected.add(name)
    if not args.store:
        if apk.read(prefix + "book.json") != (stage / "book/book.json").read_bytes():
            sys.exit("Missing or stale English reader")
        expected.add(prefix + "book.json")
    for key in ids:
        name = f"{prefix}audio/{key}.m4a"
        data = apk.read(name)
        if not data or data != (audio / f"{key}.m4a").read_bytes():
            sys.exit(f"Empty or stale recording: {key}")
        if not bundle and apk.getinfo(name).compress_type != zipfile.ZIP_STORED:
            sys.exit(f"Android MediaPlayer needs uncompressed audio: {name}")
        expected.add(name)
    for name in apk.namelist():
        if name.endswith("/") or name in expected:
            continue
        if "assets/" in name or name.lower().endswith((".pdf", ".onnx", ".jks", ".p12", ".keystore")):
            sys.exit(f"Unexpected file in package: {name}")
print(f"Verified {len(files)} lesson files and {len(ids)} recordings in {args.package.name}")
