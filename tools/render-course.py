"""Render Bao's new citation syllables locally. A verified take survives a restart."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from bao_score import DIRECTIONS, HERE, contour, direct, expression, score
from bao_singer import ARCHIVES, BANK, VOCODER, Singer, dictionary, encode, extract, save
from bao_tones import measure

DIRECTIONS_BY_TOKEN = json.loads((DIRECTIONS / 'syllables.json').read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render(singer, lex, folder, token):
    # No character-dependent voice effects in a citation reading. Homophones
    # share the same audio, including the tone. The dictionary uses v for ü.
    if not re.fullmatch('[a-z]{1,6}[0-4]', token):
        raise ValueError(f'Bad syllable {token}')
    key = 's' + token
    py, tone = token[:-1], int(token[-1])
    line = [dict(ch=py, py=py, spoken=tone, word=0, mark='。')]
    edits = {}
    if token in DIRECTIONS_BY_TOKEN:
        edit = DIRECTIONS_BY_TOKEN[token]
        frames = edit['dur']
        if edit.get('split'):
            # Pinyin shortens iou to iu after an initial. Time the vowel
            # transitions separately, under one continuous tone and one cue.
            onset, final = lex[py]
            vowels = {'iu': ['i', 'o', 'u'], 'iao': ['i', 'ao']}[final]
            lex = {**lex, py: [onset, *vowels]}
        if len(frames) != len(lex[py]) or not all(type(n) is int and n > 0 for n in frames):
            raise ValueError(f'Check phoneme timing for {token}')
        direction = dict(py=py, tone=tone, dur=frames)
        if edit.get('split'):
            attack = frames[0] / sum(frames)
            direction['hz'] = contour(tone, attack, False, False, True, True, True, None)
            direction['act'] = expression(tone, attack, False, False, True, True)
        if 'act' in edit:
            direction['act'] = edit['act']
        edits['1'] = direction
    parts = direct(key, line, lex, edits=edits)
    ds = score(line, parts, lex)
    fingerprint = hashlib.sha256(json.dumps([ARCHIVES, ds], sort_keys=True).encode()).hexdigest()
    files = [folder / f'{key}.{ext}' for ext in ('opus', 'm4a')]
    receipt = folder / f'{key}.json'
    if receipt.is_file() and all(path.is_file() for path in files):
        old = json.loads(receipt.read_bytes())
        if old.get('hash') == fingerprint and old['files'] == {p.name: digest(p) for p in files}:
            return 'cached'
    path = folder / f'{key}.wav'
    cues = ds['bao_cues']
    for attempt in range(8):
        save(path, singer.render(ds))
        if measure(path, cues, [tone])[0][0] < 6:
            continue
        encode(path, folder/key)
        tests = [measure(p, cues, [tone])[0] for p in files]
        if all(value >= 0 for value, hz in tests):
            result = dict(hash=fingerprint, cues=cues, files={p.name: digest(p) for p in files})
            tmp = receipt.with_suffix('.tmp')
            tmp.write_text(json.dumps(result, sort_keys=True) + '\n')
            tmp.replace(receipt)
            return f'take {attempt+1}'
    raise ValueError(f'Review the tone of {key}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('syllables', type=Path, help='One numbered syllable per line')
    parser.add_argument('--out', type=Path, default=HERE.parent/'.cache/course/takes')
    parser.add_argument('--threads', type=int, default=2)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    bank = extract(args.archives, BANK)
    vocoder = extract(args.archives, VOCODER)
    lex = dictionary(bank)
    singer = Singer(bank, vocoder, threads=args.threads)
    tokens = sorted({row.split()[0] for row in args.syllables.read_text(encoding='utf-8').splitlines() if row.strip()})
    failures = []
    for i, t in enumerate(tokens, 1):
        try:
            print(f'{i}/{len(tokens)} {t}', render(singer, lex, args.out, t), flush=True)
        except ValueError as exc:
            failures.append(t)
            print(exc, flush=True)
    if failures:
        raise SystemExit('Check ' + ', '.join(failures))


if __name__ == '__main__':
    main()
