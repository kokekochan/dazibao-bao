"""Verify the book and every recording in a built internal desktop installation."""
from pathlib import Path
import sys

from course_data import ROOT, read, require

app = Path(sys.argv[1]).resolve(strict=True)
stage = ROOT/'.cache/internal'
expected = {path.name: path for path in (stage/'audio').iterdir()}
expected['book.json'] = stage/'book/book.json'
found = set()
for file in app.rglob('*'):
    if not file.is_file():
        continue
    require(file.suffix.lower() not in ('.pdf', '.onnx', '.p12', '.jks', '.keystore'), f'Unexpected file {file}')
    if (file.parent.name != 'audio' and file.name != 'book.json' and
            file.suffix.lower() not in ('.opus', '.m4a', '.wav', '.mp3', '.flac')):
        continue
    require(file.name in expected and file.name not in found, f'Unexpected file {file}')
    require(expected[file.name].read_bytes() == file.read_bytes(), f'Stale file {file}')
    found.add(file.name)
require(found == expected.keys(), f'Missing {len(expected.keys()-found)} resources')
book = read(expected['book.json'])
require(len(book['chapters']) == 33 and sum(len(c['quotes']) for c in book['chapters']) == 427,
        'Incomplete book')
print(f'Verified 427 passages and {len(found)-2} encoded recordings in {app.name}')
