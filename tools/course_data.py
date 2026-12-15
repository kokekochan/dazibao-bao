"""Compile the full Mandarin course from local data. No model or network required."""
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LESSON = ROOT / 'desktop/src/lesson'
DATA = ROOT / 'internal/mandarin'
HAN = re.compile('[一-鿿]')
TONES = ('āēīōūǖ', 'áéíóúǘ', 'ǎěǐǒǔǚ', 'àèìòùǜ')


def read(path):
    return json.loads(path.read_bytes())


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '\n'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def marked(token):
    """Turn a numbered citation reading into standard pinyin, including ü."""
    require(re.fullmatch('[a-z]{1,6}[0-4]', token), f'Bad pinyin {token}')
    syllable, tone = token[:-1].replace('v', 'ü'), int(token[-1])
    vowels = 'aeiouü'
    if not tone:
        return syllable
    # Prefer a or e, then ou. Otherwise mark the last vowel (iu and ui).
    i = next((syllable.index(s) for s in ('a', 'e', 'ou') if s in syllable), None)
    if i is None:
        i = max(i for i, c in enumerate(syllable) if c in vowels)
    accent = TONES[tone-1][vowels.index(syllable[i])]
    return syllable[:i] + accent + syllable[i+1:]


def catalogue():
    """The first row per character gives its default reading. Longest context wins."""
    daily = read(LESSON / 'lessons.json')
    clips, approved = {}, {}
    for line in daily.values():
        for tile in line:
            py = unicodedata.normalize('NFC', tile['solo'].lower())
            clips.setdefault(py, tile['audio'])
            approved[tile['ch'], py] = tile['audio']
    rules = defaultdict(list)
    table = defaultdict(list)
    wanted = set()
    with (DATA/'readings.tsv').open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            ch, token, meaning = (row[k] for k in ('character', 'pinyin', 'meaning'))
            py = marked(token)
            require(HAN.fullmatch(ch) and meaning.strip() and '?' not in meaning, f'Incomplete entry {row}')
            require(all(r['py'] != py for r in table[ch]), f'Duplicate reading {ch} {py}')
            sound = approved.get((ch, py)) or clips.get(py)
            if not sound:
                wanted.add(token)
                sound = 's' + token
            for phrase in (row['contexts'] or '').split():
                require(phrase.count(ch) == 1, f'Ambiguous context {ch} {phrase}')
                rules[ch].append((phrase, phrase.index(ch), len(table[ch])))
            table[ch].append(dict(py=py, audio=sound, meaning=meaning))
    for ch in rules:
        rules[ch].sort(key=lambda r: -len(r[0]))
    return daily, table, rules, sorted(wanted)


def edition():
    """Keep the original PDF extraction intact. Apply checked edits only to the reader."""
    source = read(DATA/'quotations.json')
    edits = read(DATA/'errata.json')
    for chapter in source['chapters']:
        for q in chapter['quotes']:
            for key in ('text', 'source'):
                q['en'][key] = ' '.join(q['en'][key].split())
            for field, replacements in edits.pop(q['id'], {}).items():
                require(field in ('en.source', 'en.text', 'zh.source'), f'Unexpected correction {field}')
                lang, key = field.split('.')
                for before, after in replacements:
                    value = q[lang][key]
                    require(before and value.count(before) == 1, f"Review {q['id']} {field}: {before}")
                    q[lang][key] = value.replace(before, after)
    require(not edits, f'Unknown correction IDs: {list(edits)}')
    return source


def compile_course():
    daily, table, rules, wanted = catalogue()
    source = edition()
    cards, used, ids = {}, set(), set()
    total = 0

    def example(ch, index, qid, offset):
        readings = cards.setdefault(ch, table[ch])
        require(readings, f'No reading for {ch}')
        reading = readings[index]
        reading.setdefault('example', [qid, offset])

    for number, chapter in enumerate(source['chapters'], 1):
        require(chapter['n'] == number and chapter['quotes'], f'Bad chapter {number}')
        for index, q in enumerate(chapter['quotes'], 1):
            qid = q['id']
            require(qid == f'c{number:02}q{index:02}', f'Unexpected passage {qid}')
            ids.add(qid)
            sentence = q['zh']['text']
            variants = {}
            count = 0
            for match in HAN.finditer(sentence):
                ch = match.group()
                pick = 0
                for phrase, prefix, which in rules.get(ch, ()):
                    start = match.start()-prefix
                    if start >= 0 and sentence.startswith(phrase, start):
                        pick = which
                        used.add((ch, phrase))
                        break
                if pick:
                    variants[count] = pick
                example(ch, pick, qid, count)
                count += 1
            q['variants'] = variants
            total += count
    require((len(source['chapters']), len(ids), total, len(cards)) == (33, 427, 50924, 1597),
            'Check the bilingual edition and the Han character ranges')
    for key, line in daily.items():
        for pos, tile in enumerate(line):
            ch = tile['ch']
            ix = next((i for i, r in enumerate(table[ch]) if r['py'] == tile['solo']), None)
            require(ix is not None, f'Daily reading missing for {ch} {tile["solo"]}')
            example(ch, ix, key, pos)
    require(len(cards) == 1604 and cards.keys() == table.keys(), 'Unexpected character set')
    unused = {(ch, p) for ch in rules for p, _, _ in rules[ch]} - used
    require(not unused, f'Unused contexts {sorted(unused)}')
    missing = [(ch, r['py']) for ch in cards for r in cards[ch] if 'example' not in r]
    require(not missing, f'No examples for {missing}')
    # Seven characters only occur in Daily. Their cards need the original
    # quotations for context, without selecting a different day.
    extras = {r['example'][0] for rs in cards.values() for r in rs if r['example'][0] in daily}
    examples = {}
    for q in read(ROOT/'quotes/quotes.json')['quotes']:
        if q['id'] not in extras:
            continue
        ref = q['source']
        examples[q['id']] = dict(
            zh=dict(text=q['zh'], source=f"{ref['zh']} {ref['year']}"),
            en=dict(text=q['tr']['en'], source=f"{ref['en']} · {ref['year']}"))
    require(examples.keys() == extras, 'Missing daily example')
    return dict(chapters=source['chapters'], cards=cards, dailyExamples=examples), wanted


def load_strokes(course, output):
    """Unpack only the listed additions. The daily stroke files are unchanged."""
    daily = read(LESSON/'characters.json')
    meta = read(DATA/'extra.json')
    require(set(meta) == course['cards'].keys() - daily.keys(), 'Wrong set of extra cards')
    with zipfile.ZipFile(DATA/'strokes.zip') as archive:
        require(sorted(archive.namelist()) == sorted(c+'.json' for c in meta), 'Unexpected stroke files')
        for ch, info in meta.items():
            raw = archive.read(ch+'.json')
            strokes = json.loads(raw)
            require(info['radical'] and info['count'] == len(strokes['strokes']) == len(strokes['medians']) > 0
                    and all(strokes['strokes']) and all(strokes['medians']), f'Invalid strokes for {ch}')
            (output/(ch+'.json')).write_bytes(raw)
    course['extra'] = meta


def load_voices(wanted, output):
    receipts = read(DATA/'voices.json')
    require(set(receipts) == set(wanted), 'Wrong syllables in the recording list')
    with zipfile.ZipFile(DATA/'voices.zip') as archive:
        names = [f's{token}.{ext}' for token in wanted for ext in ('opus','m4a')]
        require(sorted(archive.namelist()) == sorted(names), 'Unexpected audio files')
        for token in wanted:
            record = receipts[token]
            require(len(record['cues']) == 1 and record['cues'][0][2] == int(token[-1]),
                    f'Wrong tone for {token}')
            for ext in ('opus','m4a'):
                name = f's{token}.{ext}'
                data = archive.read(name)
                require(len(data) > 1024 and sha(data) == record['files'][name], f'Bad recording {name}')
                (output/name).write_bytes(data)
