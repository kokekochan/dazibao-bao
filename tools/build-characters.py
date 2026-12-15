"""Rebuild local assets from npm hanzi-writer-data 2.0.1 and Unicode 16."""
import argparse
import json
import shutil
from pathlib import Path

OUT = Path(__file__).resolve().parents[1]/'desktop/src/lesson'
parser = argparse.ArgumentParser()
parser.add_argument('modules', type=Path)
parser.add_argument('radicals', type=Path)
parser.add_argument('rs', type=Path)
args = parser.parse_args()
radicals = {}
for row in args.radicals.read_text().splitlines():
    if row and not row.startswith('#'):
        key, _, char = row.split(';')
        radicals[key] = chr(int(char,16))
index = {}
for row in args.rs.read_text().splitlines():
    code, val = row.split('\t')
    span = [int(x,16) for x in code.split('..')]
    for cp in range(span[0], span[-1]+1):
        index[chr(cp)] = val.split('.')[0]

lessons = json.loads((OUT/'lessons.json').read_text())
chars = {}
for ch in sorted({t['ch'] for line in lessons.values() for t in line}):
    src = args.modules/'hanzi-writer-data'/f'{ch}.json'
    data = json.loads(src.read_text())
    if not data['strokes'] or len(data['medians']) != len(data['strokes']):
        raise ValueError(ch)
    shutil.copyfile(src, OUT/'strokes'/src.name)
    chars[ch] = dict(radical=radicals[index[ch]], count=len(data['strokes']))
(OUT/'characters.json').write_text(json.dumps(chars,ensure_ascii=False,indent=1)+'\n')
