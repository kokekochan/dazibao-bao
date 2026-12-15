#!/usr/bin/env python3
"""Read quotations aloud the way a class recites them together.

One line is spoken once by an offline neural voice (Piper), then copied into
eight "children": each pitched up with its formants (a child's voice is higher
and smaller, not just faster), a little faster or slower, starting a few
milliseconds early or late, a little louder or softer, standing somewhere
else in the room. They are mixed with a short classroom echo and normalised.
Everything random is seeded by the quotation's id, so the same quote always
sounds the same and CI can cache the result.

  recite.py --text "Example." --lang en --seed demo --out demo.opus
  recite.py --all --outdir audio/        # the book (en)

Needs Python with `piper-tts`, the voices (see --voices), and ffmpeg built
with rubberband and libopus.
"""
import argparse
import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
import threading
import wave
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICES = {"en": "en_US-ljspeech-high"}
RECIPE = "class-v1"           # bump when the sound changes, so caches re-render
CHILDREN = 8


def default_voice_dir():
    return os.environ.get("DAZIBAO_VOICES") or os.path.expanduser("~/.local/share/dazibao/piper/voices")


_loaded = {}
_voice_lock = threading.Lock()   # one Piper synthesis at a time; the ffmpeg work runs in parallel


def speak(text, lang, voice_dir, wav_path):
    with _voice_lock:
        _speak(text, lang, voice_dir, wav_path)


def _speak(text, lang, voice_dir, wav_path):
    try:  # imported late so --help works without it; renamed in piper-tts 1.4
        from piper_tts import PiperVoice
    except ImportError:
        from piper import PiperVoice
    if lang not in _loaded:
        model = os.path.join(voice_dir, VOICES[lang] + ".onnx")
        if not os.path.isfile(model):
            sys.exit(f"recite: voice {VOICES[lang]} not found in {voice_dir}")
        _loaded[lang] = PiperVoice.load(model)
    with wave.open(wav_path, "wb") as out:
        _loaded[lang].synthesize_wav(text, out)


def class_filter(seed):
    rng = random.Random("dazibao:" + seed)
    parts = [f"[0:a]asplit={CHILDREN}" + "".join(f"[s{i}]" for i in range(CHILDREN))]
    for i in range(CHILDREN):
        pitch = rng.uniform(1.28, 1.42)          # about 4-6 semitones up, formants shifted with it
        tempo = rng.uniform(0.97, 1.03)
        delay = int(rng.uniform(0, 90))
        volume = rng.uniform(0.75, 1.0)
        place = (i + rng.uniform(-0.3, 0.3)) / (CHILDREN - 1)   # spread left to right
        left, right = 1.0 - 0.7 * place, 0.3 + 0.7 * place
        parts.append(
            f"[s{i}]rubberband=pitch={pitch:.3f}:tempo={tempo:.3f}:formant=shifted,"
            f"adelay={delay}:all=1,volume={volume:.2f},"
            f"pan=stereo|c0={left:.2f}*c0|c1={right:.2f}*c0[v{i}]")
    parts.append("".join(f"[v{i}]" for i in range(CHILDREN)) +
                 f"amix=inputs={CHILDREN}:duration=longest:normalize=0,volume=0.3,"
                 "aecho=0.8:0.55:38|64:0.22|0.12,"   # a small, hard-walled classroom
                 "loudnorm=I=-18:TP=-1.5,aresample=48000[out]")
    return ";".join(parts)


def recite(text, lang, seed, out_path, voice_dir):
    with tempfile.TemporaryDirectory() as tmp:
        dry = os.path.join(tmp, "voice.wav")
        speak(text, lang, voice_dir, dry)
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", dry,
               "-filter_complex", class_filter(seed), "-map", "[out]",
               "-c:a", "libopus", "-b:a", "48k", "-ac", "2", out_path + ".tmp.opus"]
        subprocess.run(cmd, check=True)
        os.replace(out_path + ".tmp.opus", out_path)
    to_m4a(out_path)


def to_m4a(opus_path):
    """An AAC copy for players without Opus (macOS and Windows webviews, older Android)."""
    m4a = opus_path[:-5] + ".m4a"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", opus_path,
                    "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", m4a + ".tmp.m4a"], check=True)
    os.replace(m4a + ".tmp.m4a", m4a)


def jobs():
    """Keep the original English book voice and its cache separate."""
    book = os.path.join(ROOT, "book", "book.json")
    if os.path.isfile(book):
        with open(book, encoding="utf-8") as handle:
            for chapter in json.load(handle)["chapters"]:
                for q in chapter["quotes"]:
                    yield q["id"], q["text"], "en"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--text")
    ap.add_argument("--lang", choices=sorted(VOICES), default="en")
    ap.add_argument("--seed", default="dazibao")
    ap.add_argument("--out")
    ap.add_argument("--all", action="store_true", help="render every English book quotation")
    ap.add_argument("--outdir", default=os.path.join(ROOT, "audio"))
    ap.add_argument("--voices", default=default_voice_dir())
    ap.add_argument("--only", help="with --all: only ids starting with this (e.g. q or c01)")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1), help="with --all: lines rendered at once")
    args = ap.parse_args()

    if not args.all:
        if not args.text or not args.out:
            ap.error("give --text and --out, or --all")
        recite(args.text, args.lang, args.seed, args.out, args.voices)
        return

    # Re-render only what changed: a manifest maps id -> hash(text, voice, recipe).
    manifest_path = os.path.join(args.outdir, "manifest.json")
    try:
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
    except (OSError, ValueError):
        manifest = {}
    done = skipped = 0
    todo = []
    for qid, text, lang in jobs():
        if args.only and not qid.startswith(args.only):
            continue
        digest = hashlib.sha256(f"{RECIPE}|{VOICES[lang]}|{lang}|{text}".encode()).hexdigest()[:16]
        out = os.path.join(args.outdir, qid + ".opus")
        if manifest.get(qid) == digest and os.path.isfile(out):
            if not os.path.isfile(out[:-5] + ".m4a"):
                to_m4a(out)
            skipped += 1
            continue
        todo.append((qid, text, lang, digest, out))
    os.makedirs(args.outdir, exist_ok=True)
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        running = {pool.submit(recite, text, lang, qid, out, args.voices): (qid, digest) for qid, text, lang, digest, out in todo}
        for finished in as_completed(running):
            qid, digest = running[finished]
            finished.result()   # re-raise a failed render
            manifest[qid] = digest
            done += 1
            if done % 25 == 0:
                print(f"recite: {done}/{len(todo)} rendered…", flush=True)
                with open(manifest_path, "w", encoding="utf-8") as handle:
                    json.dump(manifest, handle, indent=0, sort_keys=True)
    with open(manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=0, sort_keys=True)
    print(f"recite: {done} rendered, {skipped} unchanged -> {os.path.relpath(args.outdir)}")


if __name__ == "__main__":
    main()
