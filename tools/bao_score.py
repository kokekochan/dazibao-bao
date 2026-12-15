"""Direct Bao's Mandarin speech from the curated lesson tiles."""
import json
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLE_RATE = 44100
HOP = 512
STEP = HOP / SAMPLE_RATE
LEAD = 8
RELEASE = 14
DIRECTIONS = HERE / 'bao-readings'
CORRECTIONS = json.loads((DIRECTIONS / 'phrases.json').read_text(encoding='utf-8'))

# Syllables to stress, counted from one. The repeated clauses have different
# accents. The short function words between them stay light.
ACCENTS = {
    'q01': (1, 4, 7), 'q02': (3, 6, 9), 'q04': (2, 4, 8),
    'q05': (1, 5, 7), 'q06': (2, 3, 5, 8), 'q08': (3, 6, 9, 12, 15, 16),
    'q09': (1, 3, 5, 8), 'q10': (2, 4, 6, 8), 'q11': (3, 5, 7),
    'q12': (3, 5, 6), 'q13': (3, 4, 8, 10), 'q14': (1, 7, 9, 15),
    'q15': (1, 5, 9, 12, 15, 17, 18), 'q16': (1, 4, 6, 8, 11, 15, 16, 19),
    'q17': (2, 4, 9, 11), 'q18': (2, 4, 6, 8, 10, 12, 14, 16),
    'q19': (2, 3, 6, 8), 'q20': (3, 6, 10, 11, 15, 18), 'q21': (1, 3),
    'q22': (1, 3, 5, 8), 'q23': (1, 4, 10, 13, 16, 19, 22),
    'q24': (1, 4, 7, 9, 15, 17, 20), 'q25': (2, 4, 6),
}

def jobs():
    lessons = HERE.parent / 'desktop/src/lesson/lessons.json'
    lines = json.loads(lessons.read_text(encoding='utf-8'))
    if unknown := CORRECTIONS.keys() - lines.keys():
        raise ValueError(f'Unknown lesson in the pronunciation directions: {sorted(unknown)}')
    result = lines.copy()
    for line in lines.values():
        for t in line:
            key = t['audio']
            result[key] = [dict(t, py=t['solo'], spoken=int(key[-1]), word=0, mark='。')]
    return result


def unmark(pinyin):
    # The voice dictionary spells ü as v. Preserve it when removing tone marks.
    base = unicodedata.normalize('NFD', pinyin.lower()).replace('u\u0308', 'v')
    return ''.join(c for c in base if unicodedata.category(c) != 'Mn')


def duration(py, tone, nphones, solo, pause, stress, word_end, weak):
    attack = 0
    if nphones == 2:
        if py.startswith(('sh', 'ch', 'x', 'q', 'f', 's', 'h', 'c')):
            attack = 8
        elif py.startswith(('zh', 'j', 'z', 't', 'p', 'k', 'm', 'n', 'r', 'l')):
            attack = 6
        else:
            attack = 4
        if solo:
            attack += 2
        if tone == 0:
            attack -= 1
    elif nphones != 1:
        raise ValueError(f'Unexpected phoneme count for {py}')
    vowel = [10, 13, 15, 16, 14][tone] + int(len(py) > 2) + int(py.endswith('ng'))
    if solo:
        vowel += 13
    elif pause:
        vowel += 4 if tone == 0 else 6
    elif stress:
        vowel += 3
    elif weak:
        vowel -= 2
    elif word_end:
        vowel += 1
    return [attack, vowel] if attack else [vowel + 2]


def contour(tone, attack, stress, weak, first, final, solo, prev):
    # Time is a fraction of this syllable. Start each pitch movement in
    # the vowel, especially after long unvoiced initials such as sh and x.
    onset = max(.21, attack + .035)
    if tone == 1:
        h = 306 if solo else 320 if stress else 292 if weak else 302
        if first and not solo:
            h += 5
        return [[.03, h-9], [onset, h], [.61, h+4], [.84, h+1], [.98, h-7]]
    if tone == 2:
        top = 311 if stress else 278 if weak else 294
        start = 230 if prev in (1, 2) else 214
        return [[.03, start], [onset, 201], [.53, 222], [.8, top-22], [.98, top]]
    if tone == 3:
        # A non-final third tone stays low. The full citation tone rises again.
        if final:
            return [[.04, 247], [onset, 236], [.56, 167], [.68, 174], [.97, 247]]
        return [[.04, 249], [onset, 243], [.55, 193], [.73, 169], [.97, 181]]
    if tone == 4:
        h = 332 if stress else 301 if weak else 317
        return [[.02, h-18], [onset, h], [.51, h-47], [.76, 222], [.98, 171 if final else 190]]
    if tone != 0:
        raise ValueError(f'Bad tone {tone}')
    h = 230 if prev == 3 else 205 if prev == 4 else 220
    return [[.04, h+6], [.42, h+2], [.79, h-7], [.98, h-14]]


def expression(tone, attack, stress, weak, pause, solo):
    # Time, timbre (GENC), speed (VELC) and offset to the native tension curve.
    bright = .24 if solo else .33 if stress else .26
    speed = 1.03 if solo else 1.24 if weak else 1.08 if stress else 1.16
    peak = .3 if weak else 1.28 if stress else .74
    apex = .79 if tone == 2 else max(.35, attack + .055)
    return [[.04, bright-.04, speed+.04, .13],
            [apex, bright, speed, peak],
            [.96, bright-.045, speed+.02, -1.10 if pause else -.18]]


def direct(key, line, lex, *, edits=None):
    # The two approved masters use complete, fixed directions.
    sheet = DIRECTIONS / (key + '.json')
    if sheet.is_file():
        parts = json.loads(sheet.read_text(encoding='utf-8'))
        spoken = [p for p in parts if p['py'] != 'SP']
        for p, t in zip(spoken, line, strict=True):
            if (p['py'], p['tone']) != (unmark(t['py']), t['spoken']):
                raise ValueError(f'Review the recording directions for {key}')
        return parts
    # The other lines use sparse corrections from pronunciation checks.
    # A correction cannot change a syllable or the spoken tone.
    if edits is None:
        edits = CORRECTIONS.get(key, {})
    if any(not 1 <= int(n) <= len(line) for n in edits):
        raise ValueError(f'Bad syllable index for {key}')
    solo = len(line) == 1
    parts = [dict(py='SP', dur=[16])]
    for i, t in enumerate(line):
        py, tone = unmark(t['py']), t['spoken']
        final = i == len(line)-1
        pause = final or bool(t['mark'])
        word_end = final or t['word'] != line[i+1]['word']
        first = i == 0 or bool(line[i-1]['mark'])
        prev = None if first else line[i-1]['spoken']
        stress = not solo and i+1 in ACCENTS.get(key, ())
        weak = not solo and not stress and (tone == 0 or t['ch'] in '的是了就也和都')
        edit = edits.get(str(i+1), {})
        if edit and (edit['py'], edit['tone']) != (py, tone):
            raise ValueError(f'Review the pronunciation for {key} at {i+1}')
        dur = edit.get('dur') or duration(py, tone, len(lex[py]), solo, pause, stress, word_end, weak)
        attack = 1 - dur[-1] / sum(dur)
        hz = contour(tone, attack, stress, weak, first, final, solo, prev)
        act = expression(tone, attack, stress, weak, pause, solo)
        if 'dur' in edit:
            # Slow down the articulation for individually timed sounds.
            act = [[x, b-.055, v*.94, tension*.86] for x, b, v, tension in act]
            if tone == 3 and not final:
                hz = [[.025, 247], [max(.19, attack), 237], [.48, 180], [.68, 166], [.95, 173]]
        parts.append(dict(py=py, tone=tone, dur=dur, hz=edit.get('hz', hz),
                          act=edit.get('act', act)))
        gap = (10 if t['mark'] == '、' else 17) if pause and not final else 0
        rest = edit.get('rest', gap)
        if rest:
            parts.append(dict(py='SP', dur=[rest]))
    parts.append(dict(py='SP', dur=[22]))
    return parts


# Each part uses the same timing marks. The chorus is seven fresh performances
# behind the lead. Relative onset changes fit inside a single phoneme.
# Voice colour, pitch offset in cents, timbre offset, speed factor, pan.
PARTS = (
    ('Tianning', 0, 0, 1, 0),
    ('Yining', -38, -.12, .95, -.71),
    ('Tianning', 24, .08, 1.04, .62),
    ('Yining', -15, .02, 1.06, .33),
    ('Tianning', 42, -.055, .96, -.4),
    ('Tianning', -27, -.07, 1.02, .83),
    ('Yining', 13, .05, .94, -.88),
    ('Tianning', -7, .07, 1.03, .04),
)


def score(line, parts, lex, part=0):
    """Make a DiffSinger segment. All control curves share the model hop."""
    import random
    import numpy as np
    from scipy.interpolate import PchipInterpolator

    text = ''.join(t['ch'] + t['mark'] for t in line)
    colour, cents, brightness, speed, _ = PARTS[part]
    rng = random.Random(f'{text}-{part}')
    phones, frames, counts, cues = [], [], [], []
    pitch, controls = [], []
    cursor = 0
    start = sum(parts[0]['dur']) - LEAD
    for p in parts:
        ph = lex[p['py']]
        d = list(p['dur'])
        if len(d) != len(ph) or min(d) <= 0:
            raise ValueError(f'Bad phone durations for {p["py"]}')
        n = sum(d)
        if p['py'] != 'SP':
            shift = 0
            offset = 0
            if part:
                shift = rng.choice([-1, 0, 1])
                offset = rng.uniform(-12, 12)
                if len(d) == 2:
                    d[0] += shift
                    d[1] -= shift
            ratio = 2 ** ((cents + offset) / 1200)
            for x, hz in p['hz']:
                pitch.append((cursor + x*n + shift*1.4*x*(1-x), hz*ratio))
            for x, light, pace, tension in p['act']:
                controls.append((cursor + x*n, light+brightness, pace*speed, tension))
            cues.append([(cursor-start)*STEP, (cursor+n-start)*STEP, p['tone']])
        cursor += n
        phones.extend(ph)
        counts.append(len(ph))
        frames.extend(d)
    if start < 0 or parts[0]['py'] != 'SP' or parts[-1]['py'] != 'SP' or len(cues) != len(line):
        raise ValueError(f'Bad timing for {text}')

    def curve(points, index=1):
        times = np.array([p[0] for p in points])
        values = [p[index] for p in points]
        times_in_frames = np.clip(np.arange(cursor) + .5, times[0], times[-1])
        return ' '.join(map(str, PchipInterpolator(times, values)(times_in_frames).astype('float32')))

    return dict(offset=0, text=text, ph_seq=' '.join(phones),
                ph_num=' '.join(map(str, counts)),
                ph_dur=' '.join(str(d*STEP) for d in frames),
                f0_seq=curve(pitch), f0_timestep=STEP,
                gender=curve(controls), gender_timestep=STEP,
                velocity=curve(controls, 2), velocity_timestep=STEP,
                bao_tension_offset=curve(controls, 3), bao_cues=cues,
                spk_name=colour)
