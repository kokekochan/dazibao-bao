"""Measure pitch on the rendered audio, independently of the input curves."""
import subprocess

import numpy as np
import parselmouth as pm

from bao_score import RELEASE, STEP


def check(v, tone, final):
    # Median within each quarter rejects short pitch-tracker errors.
    a,b,c,d = [np.median(part) for part in np.array_split(v,4)]
    span = max(a,b,c,d)-min(a,b,c,d)
    if tone == 1:
        return min(28-span, min(a,b,c,d)-265)
    if tone == 2:
        return min(d-a-20, d-b-10)
    if tone == 3:
        return min(210-min(b,c), a-min(b,c)-12, d-min(b,c)-12 if final else 210-d)
    if tone == 4:
        return min(a-d-45, b-d-15)
    return min(255-max(a,b,c,d), 55-span)


def decode(path, end, channels=1):
    """Reject missing audio, extra material after the reading and clipping."""
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-nostdin', '-xerror', '-i', str(path),
                                   '-ar', '24000', '-ac', str(channels), '-f', 'f32le', '-'])
    values = np.frombuffer(raw, '<f4')
    if not len(values) or not np.isfinite(values).all() or np.max(np.abs(values)) >= 1:
        raise ValueError(f'Empty, invalid or clipped recording {path}')
    # Allow one AAC frame of padding and a small sample-rate conversion margin.
    if abs(len(values) / (24000 * channels) - end - RELEASE * STEP) > .03:
        raise ValueError(f'Recording length differs from the score in {path}')
    if channels == 2:
        left, right = values[::2], values[1::2]
        if np.array_equal(left, right) or min(np.max(np.abs(left)), np.max(np.abs(right))) < .01:
            raise ValueError(f'Expected a stereo Class recording in {path}')
    return values


def measure(path, cues, tones):
    values = decode(path, cues[-1][1])
    sound = pm.Sound(values, 24000)
    pitch = sound.to_pitch(.005, 110, 510)
    f = pitch.selected_array['frequency']
    ts = pitch.xs()
    results = []
    for i, ((a, b, t), expected) in enumerate(zip(cues, tones, strict=True)):
        if not (t == expected and 0 <= a < b <= sound.duration+.03 and (not i or a >= cues[i-1][1])):
            raise ValueError(f'Bad timing or tone in {path} at syllable {i+1}')
        voiced = f[(ts >= a) & (ts < b) & (f > 0)]
        score = check(voiced, t, i == len(cues)-1) if len(voiced) >= 6 else -999
        hz = [round(np.median(y)) for y in np.array_split(voiced, 4)] if len(voiced) >= 4 else []
        results.append((float(score), hz))
    return results
