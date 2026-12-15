"""Refresh the source archives for the full course. Normal builds use the packed files."""
import argparse
from pathlib import Path
import tempfile
import zipfile

from course_data import DATA, LESSON, compact, compile_course, read, require, sha


def entry(archive, name, data):
    # Fixed ZIP metadata keeps the archive reproducible and omits local paths.
    archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)


def strokes(course, modules, radicals, unihan, dest):
    source = modules / 'hanzi-writer-data'
    require(read(source/'package.json')['version'] == '2.0.1', 'Use hanzi-writer-data 2.0.1')
    require((source/'ARPHICPL.TXT').read_bytes() == (LESSON/'licenses/Arphic.txt').read_bytes(),
            'Review stroke data terms')
    forms = {}
    for row in radicals.read_text(encoding='utf-8').splitlines():
        if row and not row.startswith('#'):
            key, _, char = row.split(';')
            forms[key] = chr(int(char, 16))
    indexes = {}
    for row in unihan.read_text(encoding='utf-8').splitlines():
        if not row or row.startswith('#'):
            continue
        code, val = row.split('\t')
        span = [int(x, 16) for x in code.split('..')]
        for cp in range(span[0], span[-1]+1):
            indexes[chr(cp)] = val.split('.')[0]
    daily = read(LESSON/'characters.json')
    extra = {}
    with zipfile.ZipFile(dest/'strokes.zip', 'w') as archive:
        for ch in sorted(course['cards']):
            raw = (source/(ch+'.json')).read_bytes()
            d = read(source/(ch+'.json'))
            require(len(d['strokes']) == len(d['medians']) > 0, f'Incomplete stroke data for {ch}')
            info = dict(radical=forms[indexes[ch]], count=len(d['strokes']))
            if ch in daily:
                require(info == daily[ch] and raw == (LESSON/'strokes'/(ch+'.json')).read_bytes(),
                        f'Daily character source changed for {ch}')
            else:
                extra[ch] = info
                entry(archive, ch+'.json', raw)
    (dest/'extra.json').write_text(compact(extra), encoding='utf-8')
    print(f'{len(extra)} additional stroke files')


def voices(wanted, takes, dest):
    # The pitch check measures the decoded media, independently of its score.
    from bao_tones import measure
    manifest = {}
    count = 0
    with zipfile.ZipFile(dest/'voices.zip', 'w') as archive:
        for token in wanted:
            record = read(takes / f's{token}.json')
            manifest[token] = record
            tone = int(token[-1])
            for ext in ('opus','m4a'):
                name = f's{token}.{ext}'
                path = takes/name
                data = path.read_bytes()
                require(sha(data) == record['files'][name], f'Changed take {name}')
                value, pitch = measure(path, record['cues'], [tone])[0]
                require(value >= 0, f'Review tone {token} in {name} at {pitch}')
                entry(archive, name, data)
                count += 1
    (dest/'voices.json').write_text(compact(manifest), encoding='utf-8')
    print(f'{count} encoded files passed tone, duration and peak checks')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--strokes', nargs=3, type=Path, metavar=('NODE_MODULES', 'CJKRadicals', 'kRSUnicode'))
    parser.add_argument('--syllables', type=Path, help='Write the list of extra syllables to render')
    parser.add_argument('--voices', type=Path, help='Check a folder of takes and pack the required ones')
    args = parser.parse_args()
    course, wanted = compile_course()
    print(f'{len(course["cards"])} characters, {sum(map(len,course["cards"].values()))} readings, '
          f'{len(wanted)} additional syllables')
    if args.syllables:
        args.syllables.write_text('\n'.join(wanted)+'\n', encoding='utf-8')
    with tempfile.TemporaryDirectory(dir=DATA) as stage:
        out = Path(stage)
        if args.strokes:
            strokes(course, *args.strokes, out)
        if args.voices:
            voices(wanted, args.voices, out)
        for file in out.iterdir():
            file.replace(DATA/file.name)


if __name__ == '__main__':
    main()
