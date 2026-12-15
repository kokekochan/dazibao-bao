"""Local inference with the published Mandarin Yining 2024.05.15 DiffSinger release."""
import hashlib
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import onnxruntime as ort
from scipy.io import wavfile
import yaml

from bao_score import HOP, LEAD, RELEASE, SAMPLE_RATE, STEP

BANK = 'yining-diffsinger-2024.05.15.zip'
VOCODER = 'nsf_hifigan_44.1k_hop512_128bin_2024.02.oudep'
ARCHIVES = {
    BANK: '6cf7a37e754c147be0a7b347d0ea6f9880ede099daae6753208d2ba4372547f1',
    VOCODER: 'ab949b2a6a85dd638888d03d8e9566fab5bffe18cc5377ec32a8d264d92feee2',
}


def extract(archives, name):
    """Check each archive. Keep the complete release, including its notices."""
    archive = archives / name
    dest = archives / ARCHIVES[name]
    if dest.is_dir():
        return dest
    with archive.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != ARCHIVES[name]:
            raise ValueError(f'Unexpected SHA-256 for {archive}')
    with tempfile.TemporaryDirectory(dir=archives) as tmp, zipfile.ZipFile(archive) as bank:
        # The original voice archive uses Windows separators, even on Linux.
        for item in bank.infolist():
            file = (Path(tmp) / item.filename.replace('\\', '/')).resolve()
            if not file.is_relative_to(Path(tmp).resolve()):
                raise ValueError(f'Unsafe archive path {item.filename}')
            if item.is_dir():
                file.mkdir(parents=True, exist_ok=True)
            else:
                file.parent.mkdir(parents=True, exist_ok=True)
                with bank.open(item) as src, file.open('xb') as out:
                    shutil.copyfileobj(src, out)
        Path(tmp).rename(dest)
    return dest


def dictionary(bank):
    lex = {}
    for entry in (bank/'dictionary.txt').read_text(encoding='utf-8-sig').splitlines():
        if entry.strip():
            key, *phones = entry.split()
            lex[key] = phones
    lex['SP'] = ['SP']
    return lex


def config(folder):
    cfg = yaml.safe_load((folder/'dsconfig.yaml').read_text(encoding='utf-8-sig'))
    if cfg['sample_rate'] != SAMPLE_RATE or cfg['hop_size'] != HOP:
        raise ValueError(f'Unsupported DiffSinger configuration in {folder}')
    table = (folder/cfg['phonemes']).read_text(encoding='utf-8-sig').split()
    return cfg, {phone: i for i, phone in enumerate(table)}


def sequence(values, dtype=np.float32):
    return np.array([values], dtype=dtype)


class Singer:
    def __init__(self, bank, vocoder, threads=2):
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.log_severity_level = 3

        def session(path):
            return ort.InferenceSession(str(path), options, providers=['CPUExecutionProvider'])

        var = bank/'dsvariance'
        v, self.vocab = config(var)
        a, self.phones = config(bank)
        self.depth = np.array(a['max_depth'], np.int64)
        self.speakers = {key: np.fromfile(bank/(key+'.emb'), '<f4') for key in ('Tianning', 'Yining')}
        self.linguistic = session(var/v['linguistic'])
        self.variance = session(var/v['variance'])
        self.acoustic = session(bank/a['acoustic'])
        voc = yaml.safe_load((vocoder/'vocoder.yaml').read_text(encoding='utf-8-sig'))
        self.vocoder = session(vocoder/voc['model'])

    def render(self, ds, backing=False):
        """Apply the expression curves before synthesis. No pitch shifting of audio."""
        phones = ds['ph_seq'].split()
        counts = list(map(int, ds['ph_num'].split()))
        durations = [round(float(t)/STEP) for t in ds['ph_dur'].split()]
        n = sum(durations)
        if sum(counts) != len(phones) or len(phones) != len(durations) or min(durations) <= 0:
            raise ValueError('Inconsistent phoneme timing')
        word_dur = np.add.reduceat(durations, np.cumsum([0] + counts[:-1]))
        dur = sequence(durations, np.int64)

        def lane(key):
            values = np.fromstring(ds[key], dtype=np.float32, sep=' ')
            if len(values) != n or not np.isfinite(values).all():
                raise ValueError(f'Bad {key} curve for {ds["text"]}')
            return values[None, :]

        f0 = lane('f0_seq')
        encoded = self.linguistic.run(None, dict(
            tokens=sequence([self.vocab[p] for p in phones], np.int64),
            word_div=sequence(counts, np.int64), word_dur=sequence(word_dur, np.int64)))[0]
        tension = self.variance.run(None, dict(
            encoder_out=encoded, ph_dur=dur, pitch=69 + 12*np.log2(f0/440),
            retake=np.ones((1, n, 1), dtype=bool), tension=np.zeros_like(f0),
            speedup=np.array(20, np.int64)))[0]
        speaker = self.speakers[ds['spk_name']]
        mel = self.acoustic.run(None, dict(
            tokens=sequence([self.phones[p] for p in phones], np.int64),
            durations=dur, f0=f0, gender=lane('gender'), velocity=lane('velocity'),
            tension=tension + lane('bao_tension_offset'), depth=self.depth,
            spk_embed=np.broadcast_to(speaker, (1, n, len(speaker))).copy(),
            speedup=np.array(20 if backing else 10, np.int64)))[0]
        wave = self.vocoder.run(None, {'mel': mel, 'f0': f0})[0].reshape(-1)
        if len(wave) != n*HOP or not np.isfinite(wave).all():
            raise ValueError(f'Invalid waveform for {ds["text"]}')
        start = (durations[0] - LEAD)*HOP
        stop = (n - durations[-1] + RELEASE)*HOP
        if not (0 <= start < stop <= len(wave)):
            raise ValueError('Insufficient padding in score')
        out = wave[start:stop].copy()
        out[:441] *= np.linspace(0, 1, 441)
        out[-882:] *= np.linspace(1, 0, 882)
        return out


def save(path, samples):
    """Apply one constant gain. Limit true peaks without compression or echo."""
    channels = 1 if samples.ndim == 1 else samples.shape[1]
    command = ['ffmpeg', '-hide_banner', '-nostats', '-f', 'f32le',
               '-ar', str(SAMPLE_RATE), '-ac', str(channels), '-i', '-',
               '-af', 'apad=pad_dur=0.4,ebur128=peak=true', '-f', 'null', '-']
    proc = subprocess.run(command, input=samples.astype('<f4').tobytes(),
                          capture_output=True, check=True)
    stats = proc.stderr.decode()
    loudness = float(re.findall(r'I:\s+(-?\d+\.\d+) LUFS', stats)[-1])
    peak = float(re.findall(r'Peak:\s+(-?\d+\.\d+) dBFS', stats)[-1])
    gain = min(-19 - loudness, -2.5 - peak)
    samples = samples * 10**(gain/20)
    if not .01 < np.max(np.abs(samples)) < .94:
        raise ValueError(f'Silent or overloaded signal for {path}')
    wavfile.write(path, SAMPLE_RATE, np.rint(samples*32767).astype('<i2'))
    return round(loudness + gain, 1), round(peak + gain, 1)


def encode(src, dest, group=False):
    """Encode each format directly from PCM to avoid two lossy generations."""
    for ext, codec, rate in [('opus', 'libopus', 80), ('m4a', 'aac', 112)]:
        path = dest.with_suffix('.'+ext)
        tmp = path.with_suffix('.tmp.'+ext)
        subprocess.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-y', '-i', str(src),
                        '-map_metadata', '-1', '-fflags', '+bitexact', '-c:a', codec, '-b:a', str(rate + (48 if group else 0))+'k',
                        str(tmp)], check=True)
        tmp.replace(path)
