"""Inspect a packaged store app, a Windows installation or an unpacked Linux package."""
import json
from hashlib import sha256
from pathlib import Path
import sys

app = Path(sys.argv[1]).resolve(strict=True)
root = Path(__file__).resolve().parents[1]
approved = json.loads((root / "tools/bao-readings/approved.json").read_bytes())
expected = {name: digest for take in approved.values() for name, digest in take["files"].items()}
found = set()
for file in app.rglob("*"):
    if not file.is_file():
        continue
    if file.name in ("book.json", "course.json") or file.suffix.lower() in (".pdf", ".onnx", ".p12", ".jks", ".keystore"):
        sys.exit(f"Private content in store app: {file}")
    if file.name == "lesson-times.json":
        if json.loads(file.read_bytes()) != approved:
            sys.exit(f"Unexpected timing data: {file}")
    elif file.parent.name == "audio" or file.suffix.lower() in (".m4a", ".opus", ".wav", ".flac", ".mp3"):
        if file.name in found or sha256(file.read_bytes()).hexdigest() != expected.get(file.name):
            sys.exit(f"Duplicate or unexpected audio file: {file}")
        found.add(file.name)
if found != expected.keys():
    sys.exit(f"Missing {len(expected.keys() - found)} approved recordings")
print(f"Verified all {len(found)} store recordings and no book in {app.name}")
