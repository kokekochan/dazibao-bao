# Voices

## Bao in the Mandarin lessons

**Non-commercial use only.** Bao uses the sweet Tianning (甜柠) colour of
[Yining (苡柠) 2024.05.15](https://github.com/oxygen-dioxide/Yining-DiffSinger-mirror/releases/tag/2024.05.15).
The voice provider is [苡柠](https://space.bilibili.com/699606764).
The voicebank author is [风语_Mix](https://space.bilibili.com/3546382849804469).

The [Yining terms](https://github.com/oxygen-dioxide/Yining-DiffSinger-mirror/blob/HEAD/LICENSE.md)
allow the recordings in this free, non-commercial app. Do not use the
recordings for AI training. For commercial use, get permission from the
voicebank team first (QQ group 862913986). Keep the voicebank together.
Do not sell it, charge for it or use its components separately. Follow
the content conditions in the original terms.

[DiffSinger](https://github.com/openvpi/DiffSinger) is an OpenVPI project
under the [Apache License 2.0](desktop/src/lesson/licenses/Apache-2.0.txt).
The [OpenVPI Community Vocoder](https://github.com/openvpi/vocoders/releases/tag/nsf-hifigan-44.1k-hop512-128bin-2024.02)
is NSF-HiFiGAN 2024.02 with 128 mel bins, a 512-sample hop and 44.1 kHz audio.
The weights use [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
[OpenVPI explains the terms for output audio](https://openvpi.github.io/vocoders/#license).
The Yining restrictions still apply. Keep all notices with the local models.
The app contains recordings and [credits](desktop/src/lesson/licenses/Bao.txt).
The app does not download or contain models.

### Performance and timing

The script reads the curated pinyin and the spoken tones in `lessons.json`.
A character card uses its own reading. A sentence uses the sound changes
from `build-lessons.py`. The app shows the original pinyin in both cases.
Each phoneme lasts a whole number of 512-sample frames. The score stores
the durations in seconds. Each tile uses those same times.

Bao uses changes in pace, emphasis and pitch before the model creates the
sound. The renderer uses the official ONNX exports of the voicebank. It
runs the linguistic, variance, acoustic and vocoder models locally from
the generated DiffSinger `.ds` scores. The custom fields `bao_tension_offset`
and `bao_cues` hold the expressive adjustments and tile times. The renderer
applies a constant gain and short fades at the outside edges.
It encodes Opus and AAC separately from the same PCM source.

The Class button uses the same timing. Bao leads seven more performances
with small differences in articulation and position. Class uses the Tianning
and standard Yining settings. Each part is generated separately. The mix
keeps Bao in the centre. It reduces the high frequencies of the seven other
voices so that Bao's consonants stay clear. It adds no echo. Changes to
the mix reuse the original takes. The pitch check measures each part during synthesis
and checks both final formats of each solo. Several voices together do
not have one reliable pitch. The final test also checks the duration,
channels and peaks of both Class files for each lesson.

The FLAC files in `tools/bao-readings` preserve the approved readings of
lessons 3 and 7 and selected readings from pronunciation tests.
Lessons 1, 7, 15, 16, 17, 18 and 19 join takes between phrases. The script
checks the hashes of each saved take and its directions. Review both if
the words change. A lesson recording contains only the quotation.

The directions for lessons 3 and 7 use one row per syllable or pause.
`phrases.json` contains changes to the timing and delivery of individual
syllables in 15 other lessons. The remaining lessons use the default rules.
Count syllables from 1. Each entry checks the pinyin and spoken tone.
`dur` lists the phoneme lengths in frames. `rest` sets the pause in frames.
`hz` gives the pitch at points in the syllable. `act` sets the timbre,
pace and tension. Both curves use a fraction of the syllable as the time.

### Rebuild the Mandarin recordings

Use Python 3.12 and FFmpeg with AAC and libopus. In a separate environment,
install the packages used to render the approved voice.

```sh
python3 -m pip install onnxruntime==1.32.0 praat-parselmouth==0.4.7 numpy==2.5.5 scipy==1.17.0 PyYAML==6.0.3
```

Download the following two files into the same folder outside the repository.
The script checks each archive before extracting it.

| Download | SHA-256 |
| --- | --- |
| [Yining 2024.05.15 ZIP](https://github.com/oxygen-dioxide/Yining-DiffSinger-mirror/releases/download/2024.05.15/yining-diffsinger-2024.05.15.zip) | `6cf7a37e754c147be0a7b347d0ea6f9880ede099daae6753208d2ba4372547f1` |
| [OpenVPI 2024.02 OUDEP](https://github.com/openvpi/vocoders/releases/download/nsf-hifigan-44.1k-hop512-128bin-2024.02/nsf_hifigan_44.1k_hop512_128bin_2024.02.oudep) | `ab949b2a6a85dd638888d03d8e9566fab5bffe18cc5377ec32a8d264d92feee2` |

```sh
python3 tools/render-chinese.py ~/voices
python3 tools/check-tones.py
```

Use `--scores` to validate the directions without synthesis. For a test,
use `--only q03 q07 --solo --out .cache/preview`. Run the check with
`--only q03 q07 --solo --audio .cache/preview`. Use a separate output directory
for partial runs. Add `--retake` to repeat specific items. The saved masters
remain fixed.

The cache uses the text, voice, model versions and performance directions.
Keep `.cache/bao/takes` to resume a run. If a backing part fails the pitch
test repeatedly, the renderer uses the lead articulation for a fresh take.
If necessary, it adjusts the pitch curve for weak falling and low tones
before synthesis. These changes do not move the character times.
The `.retake.ds` file records the directions it used. Keep
`audio/lesson-times.json` with the app recordings. The file contains the
timings and the SHA-256 checksum of each recording. Generated performances
can vary between runs.
The pitch test can find a wrong pitch curve. It cannot verify pronunciation
or how pleasant the voice sounds.

## Character practice

The course adds 657 distinct syllable and tone pairs to the approved
daily recordings. [The renderer](tools/render-course.py) uses the same
Tianning setting and citation-tone directions as the character cards.
No voice cloning or training is involved. No tease plays with a lesson.

[Syllable directions](tools/bao-readings/syllables.json) adjust 32
recordings. `dur` gives the length of each phoneme in frames. `act`
controls timbre, pace and tension. A `split` entry divides the vowel
sounds in diū and xiào into shorter parts under one continuous tone.

A normal build uses the recordings already in the repository. To make
new takes, use the same archives and dependencies as the daily renderer.
From the repository root, run the following commands.

```sh
mkdir -p .cache/course
python3 tools/build-course.py --syllables .cache/course/syllables.txt
python3 tools/render-course.py ~/voices .cache/course/syllables.txt --threads 2
python3 tools/build-course.py --voices .cache/course/takes
python3 tools/prepare-internal.py
```

If a render stops, run it again. The renderer checks each score and
recording hash before it reuses a take. The packer decodes both formats
and checks pitch, duration and peaks. Listen to changed takes before
distribution.

Speech recognition is unreliable for single syllables. Start the
listening review with these six readings. They passed the pitch tests
but the speech checks were inconclusive, even in short words.
In **Characters**, search for the character and select **Listen**.

| Character | Reading | Recording |
|---|---|---|
| 篡 | cuàn | `scuan4` |
| 耳 or 尔 | ěr | `ser3` |
| 虐 | nüè | `snve4` |
| 叟 | sǒu | `ssou3` |
| 朽 | xiǔ | `sxiu3` |
| 帚 | zhǒu | `szhou3` |

## English book

The reader asks the device for a local English voice when you select
**Read aloud**. This option needs an installed English voice. The app
does not select a network voice. It reads the current text of the passage.

The older English book script uses Piper en_US-ljspeech-high with the class effect.
The source is the [Piper voices repository](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/ljspeech/high).
The [model card](https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-en_US-ljspeech-high.tar.bz2)
identifies the LJ Speech dataset as public domain. The card does not specify
distribution rights for the rendered recordings. These builds
omit these recordings. No English model or book recording is committed here.
