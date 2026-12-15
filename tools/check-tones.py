"""Measure F0 on both playback formats and validate every solo syllable."""
import argparse
import json
from pathlib import Path

from bao_tones import decode, measure

ROOT = Path(__file__).resolve().parents[1]
AUDIO = ROOT/'audio'
LESSON = ROOT/'desktop/src/lesson'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audio', type=Path, default=AUDIO)
    parser.add_argument('--only', nargs='+', help='Check a subset of lesson and character IDs')
    parser.add_argument('--solo', action='store_true', help='Skip Class playback checks')
    args = parser.parse_args()
    timings = json.loads((args.audio/'lesson-times.json').read_text(encoding='utf-8'))
    lines = json.loads((LESSON/'lessons.json').read_text(encoding='utf-8'))
    targets = {k: [t['spoken'] for t in line] for k, line in lines.items()}
    for line in lines.values():
        for t in line:
            targets[t['audio']] = [int(t['audio'][-1])]
    failures = warnings = total = groups = 0
    for key in args.only or targets:
        tones = targets[key]
        cues = timings[key]['cues']
        for ext in ['opus', 'm4a']:
            results = measure(args.audio/f'{key}.{ext}', cues, tones)
            if key in lines and not args.solo:
                decode(args.audio/f'g{key}.{ext}', cues[-1][1], channels=2)
                groups += 1
            for i, (score, values) in enumerate(results):
                total += 1
                if score < 8:
                    failures += score < 0
                    warnings += score >= 0
                    print('FAIL' if score < 0 else 'review', key, ext, i+1, tones[i], values)
    print(f'{total} syllable checks, {failures} failed, {warnings} borderline')
    if groups:
        print(f'{groups} Class files passed the length, stereo and peak checks')
    if failures:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
