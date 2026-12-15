"""Render local DiffSinger speech for the lessons. See VOICES.md for the terms."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfiltfilt

from bao_score import HERE, LEAD, SAMPLE_RATE, STEP, PARTS, jobs, direct, score
from bao_singer import ARCHIVES, BANK, VOCODER, Singer, dictionary, extract, save, encode
from bao_tones import measure

CACHE = HERE.parent/'.cache/bao'
RECIPE = 'yining-sweet-1'
VOICE = 'Yining-Tianning-2024.05.15'
# Gain per backing voice below and above the crossover, then frequency in Hz.
# Include the balance in the mix cache key, independently of the singer scores.
CLASS_BALANCE = (.22, .06, 980)
# Hash the full line and directions together, then the lossless master.
# A changed line must never silently use the previous performance.
MASTERS = {
    'q01': ('0db567d2f3987b6fae1532b73221172e0996da37fcdfd701fd464dadd954cf54',
            '1bf2d432b1d64761bc0f157aee979c65ba8c0546941bdf7d87ff0f37f3dd970f'),
    'q03': ('64454956210ee0fc93e44487992886b086a08bead536f0336b9d01a4d3d90402',
            'f3fa7c360e2b945d96e936a8a1e559bfeb5b0aab00135b5928c885e9cc254780'),
    'q07': ('a907bd90cec160be0f42e59aaa705556c8b806fcd00747484aac2985945d3d74',
            'd4a4022a92583f524b3b7c0d80654b00d44b31807a7dee43343af51ba972b684'),
    'q12': ('12ad4018abdc5c04e76d8bea1ffb616c7ba6aa42ba70124744ed7669bf2836eb',
            'c2605808ce3991de47666a9329febdf0dac9972ff0eacc4bb21edada1e71c8a1'),
    'q15': ('5bd78f884703a16c54cf9ecbc171d3a4744551eef9039db934736d8ee4eb989d',
            'ee0caec5351e5f0ef4e639c16dd3723d48bcbb2589cea6835c27a7800848eef8'),
    'q16': ('b99928af3f1d3bd3b2d29c80ebc1b45c102ce8d36b233e1793b501ca52cf9aa4',
            'ebb43d215b08fb8280d83e7f0578b5505e7f287001d124c011a5ab0d947849a9'),
    'q17': ('2640ed09653394e907e58fc6d01bb75239fa0c763c046d97ca175b2264ba8eb9',
            '96ea20079538a159e74de2fcd961767abc89635bba05a5fd0f58edb606ae43d1'),
    'q18': ('be1c66b001e7c9d97ba2f84dbb1f508a00a86a670757d9c9a9bec822f71e4569',
            '62323fa3a2178abb2e8d426f9ccdfaa58983bed3aa9d17a380001c8dc3ddf622'),
    'q19': ('614141f131e643ce03d2e863319ebeb351c7599a56ffb56b872e0d47a13188b8',
            '3323a81cb0789cb2ec5a318fa90076af8de7cf3a7d2710bd9a2935ba527936e4'),
}


def content_hash(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def checksums(folder, targets):
    files = {}
    for key in targets:
        for ext in ('opus', 'm4a'):
            path = folder / f'{key}.{ext}'
            if not path.is_file() or not path.stat().st_size:
                return None
            files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def read_pcm(path):
    rate, pcm = wavfile.read(path)
    if rate != SAMPLE_RATE or pcm.ndim != 1 or pcm.dtype != np.int16:
        raise ValueError(f'Bad take format {path}')
    return pcm.astype(np.float64) / 32768


def mix(takes, file):
    """Keep the original performance in the centre and the other seven behind it."""
    tracks = [read_pcm(w) for w in takes]
    if len({s.tobytes() for s in tracks}) != len(PARTS):
        raise ValueError(f'Duplicate Class take in {file.name}')
    backing = np.zeros((len(tracks[0]), 2))
    for wave, part in zip(tracks[1:], PARTS[1:], strict=True):
        pan = part[-1]
        backing += wave[:, None] * np.sqrt([1.-pan, 1.+pan])
    # Leave Bao's consonants clear. Keep the low harmonics of the other
    # seven voices. Filtering in both directions preserves their timing.
    low, high, cutoff = CLASS_BALANCE
    low_pass = butter(2, cutoff, fs=SAMPLE_RATE, output='sos')
    body = sosfiltfilt(low_pass, backing, axis=0)
    save(file, tracks[0][:, None] + (high * backing + (low - high) * body))


def write_json(path, data):
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True)+'\n', encoding='utf-8')
    tmp.replace(path)


def master_for(key, line, parts):
    if key not in MASTERS:
        return None
    directions, digest = MASTERS[key]
    master = HERE/'bao-readings'/(key+'.flac')
    if content_hash([line, parts]) != directions or hashlib.sha256(master.read_bytes()).hexdigest() != digest:
        raise ValueError(f'The saved reading or directions changed for {key}. Review both together.')
    return master


def clarify(lead, weak):
    """Make a low dip or fall clearer on a new Class take. Keep the timing."""
    # The model input includes leading silence that the final file omits.
    padding = round(float(lead['ph_dur'].split()[0]) / STEP) - LEAD
    pitch = np.fromstring(lead['f0_seq'], dtype=np.float32, sep=' ')
    cues = lead['bao_cues']
    for i in weak:
        start, end, tone = cues[i]
        if tone == 3 and i < len(cues)-1:
            target = [247, 235, 181, 169, 178]
        elif tone == 4:
            target = [310, 325, 293, 218, 172]
        else:
            continue
        left, right = (padding + round(t / STEP) for t in (start, end))
        # Preserve the transitions to the neighbouring sounds.
        t = (np.arange(right-left)+.5)/(right-left)
        values = [pitch[left], *target, pitch[right-1]]
        pitch[left:right] = np.interp(t, [0, .08, .27, .52, .75, .94, 1], values)
    return dict(lead, f0_seq=' '.join(map(str, pitch)))


def record(singer, ds, take, tones, backing, master, lead=None):
    """Keep the timing. Retry weak parts at full resolution."""
    tmp = take.with_suffix('.tmp.wav')
    used = take.with_suffix('.retake.ds')
    weak_backing = set()
    for attempt in range(8):
        direction = ds
        if backing and lead and attempt >= 3:
            # A different initial length can leave too little voiced sound
            # for a dip. Use the lead articulation for a fresh performance.
            direction = clarify(lead, weak_backing) if attempt >= 4 else lead
            if attempt < 5:
                direction = dict(direction, spk_name=ds['spk_name'])
            if direction['bao_cues'] != ds['bao_cues']:
                raise ValueError(f'Class timing differs from the lead for {take.name}')
        if master:
            subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-y', '-i', str(master),
                            '-c:a', 'pcm_s16le', str(tmp)], check=True)
        else:
            save(tmp, singer.render(direction, backing=backing and attempt < 2))
        results = measure(tmp, ds['bao_cues'], tones)
        low = min(value for value, hz in results)
        if low >= 8 or (master and low >= 0):
            if direction is not ds:
                write_json(used, [direction])
            else:
                used.unlink(missing_ok=True)
            tmp.replace(take)
            return
        if master:
            break
        weak = [i+1 for i, (v, _) in enumerate(results) if v < 8]
        weak_backing.update(i-1 for i in weak)
        print(f'{take.parent.name} part {take.name[0]} take {attempt+1}: '
              f'review syllables {weak}', flush=True)
    raise ValueError(f'Check the performance for {take.name}: {results}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path, help='Folder with the two verified archives')
    parser.add_argument('--out', type=Path, default=HERE.parent/'audio')
    parser.add_argument('--cache', type=Path, default=CACHE/'takes')
    parser.add_argument('--only', nargs='+', help='Lesson or character IDs. Default is all.')
    parser.add_argument('--solo', action='store_true', help='Omit the Class performances')
    parser.add_argument('--scores', action='store_true', help='Check and save .ds files only')
    parser.add_argument('--threads', type=int, default=2)
    parser.add_argument('--retake', action='store_true', help='Render selected parts again')
    args = parser.parse_args()
    if args.retake and not args.only:
        parser.error('--retake requires --only')
    if args.threads < 1:
        parser.error('--threads must be at least one')
    lines = jobs()
    ids = args.only or list(lines)
    if unknown := set(ids)-lines.keys():
        parser.error(f'Unknown ID(s) {sorted(unknown)}')
    bank = extract(args.archives, BANK)
    vocoder = extract(args.archives, VOCODER)
    lex = dictionary(bank)
    singer = None
    args.cache.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    times = args.out/'lesson-times.json'
    manifest = json.loads(times.read_text()) if times.exists() else {}
    new = saved = 0
    for key in ids:
        line = lines[key]
        parts = direct(key, line, lex)
        master = master_for(key, line, parts)
        tones = [t['spoken'] for t in line]
        group = key.startswith('q') and not args.solo
        records = [score(line, parts, lex, i) for i in range(len(PARTS) if group else 1)]
        hashes = [content_hash([RECIPE, ARCHIVES, ds]) for ds in records]
        folder = args.cache/key
        folder.mkdir(exist_ok=True)
        takes = []
        for i, (ds, digest) in enumerate(zip(records, hashes, strict=True)):
            take = folder/f'{i}-{digest}.wav'
            takes.append(take)
            if args.scores or not take.with_suffix('.ds').is_file():
                write_json(take.with_suffix('.ds'), [ds])
        if args.scores:
            continue
        targets = [key, 'g'+key] if group else [key]
        balance = (PARTS, CLASS_BALANCE) if group else None
        fingerprint = content_hash([hashes, balance, MASTERS.get(key)])
        old = manifest.get(key, {})
        if (not args.retake and old.get('hash') == fingerprint and old.get('voice') == VOICE
                and old.get('cues') == records[0]['bao_cues'] and old.get('files')
                and old['files'] == checksums(args.out, targets)):
            saved += 1
            continue
        print(key, records[0]['text'], flush=True)
        for i, take in enumerate(takes):
            pinned = master if not i else None
            if take.is_file() and not args.retake and not pinned:
                continue
            if singer is None and not pinned:
                singer = Singer(bank, vocoder, args.threads)
            ds, = json.loads(take.with_suffix('.ds').read_text(encoding='utf-8'))
            if ds != records[i]:
                raise ValueError(f'Stale score {take.stem}')
            record(singer, ds, take, tones, i > 0, pinned, records[0])
            new += int(not pinned)
        encode(takes[0], args.out/key)
        if group:
            combined = folder/'class.wav'
            mix(takes, combined)
            encode(combined, args.out/('g'+key), group=True)
        files = checksums(args.out, targets)
        if not files:
            raise ValueError(f'Incomplete encoding of {key}')
        manifest[key] = dict(hash=fingerprint, cues=records[0]['bao_cues'], voice=VOICE, files=files)
        write_json(times, manifest)
    if not args.only and not args.scores:
        write_json(times, {k: manifest[k] for k in lines})
    print(f'{len(ids)} scores, {new} new performances, {saved} cached items')


if __name__ == '__main__':
    main()
