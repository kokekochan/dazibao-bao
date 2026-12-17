# Dazibao with Bao

Download the [full course](https://github.com/kokekochan/dazibao-bao/releases/latest/download/Dazibao-Bao.html) or [Bao’s readings](https://github.com/kokekochan/dazibao-bao/releases/latest/download/Bao-readings.html). Open the saved HTML file in your browser. No installation or account is required.

To update, close the old file and replace it. Keep the same folder, file name and browser to keep your progress. If your browser adds a number to the file name, remove the number when you replace the old copy.

You can also get the files from the repository. Open [Dazibao-Bao.html](../offline/Dazibao-Bao.html) or [Bao-readings.html](../offline/Bao-readings.html) and select **Download raw file**.

## Daily

The [daily lesson](course/daily.png) opens at today's date. Tap a character to hear it.
Use **Replay** to see the stroke order and **Write it** to practise.
**Class** and **Slow 0.7×** work with all 25 daily lines. The bar card,
tray and Android widget use the same local date and daily selection.

In English, **Say it** switches between pinyin and a guide to the sounds.
Select **?** for [pronunciation tips](say-it.md). Listen to Bao for the exact sound.

Finish different daily lines to earn [hair clips](bao.md#reading-and-rewards).
You can select earlier dates. Replays do not give extra credit.

## Chapters

Select **Start reading** or choose a chapter. Search by number, title,
text or citation. Select **Continue** to return to the last passage.
Use the arrows on the screen or the keyboard. **Next** marks a passage
as read. **Finish** opens the [end of the book](course/book-complete.png).
If you skipped a passage, you can go to the first unread passage.

Tap a character to study its reading in that passage. Use **Back**,
Escape or Android Back to return to the same place. Switch **Pinyin**
and **English** on or off. **Copy** includes both texts and citations.
The book icon opens the separate English reader with search.

Tap any picture of Bao to switch outfits. The section headings,
chapter numbers and progress marks change with her outfit. Select
**ZH** to use the [Chinese chapter index](course/chapters-zh.png).

The phone views below use the Android files in Chromium. The
[Linux chapter index](course/linux-chapters.png) and the
[saved position after restart](course/linux-resume.png) come
from the installed Debian package.

| Schoolgirl | Red Guard |
|---|---|
| ![Chapter index in navy](course/chapters-schoolgirl.png) | ![Chapter index in green](course/chapters-red-guard.png) |

| Reading | Pinyin |
|---|---|
| ![First passage and both citations](course/passage.png) | ![Pinyin above each character](course/pinyin.png) |

## Characters

**Start practice** follows the first occurrence of each character.
The book supplies 1,597 different characters. Daily adds 攀 星 桑 沧 燎 登 驻.
Search by character, pinyin with or without tone marks, or English meaning.
Tap a reading to change the meaning, audio and example. Tap the example
to see [the quotation in both languages](course/example.png). Close it to continue writing.

- **Got it** counts the character once. A completed writing exercise
  also counts it. A second attempt does not increase the count.
- **Skip** keeps an incomplete card in the queue.
- **Review later** puts the card on the review list. An incorrect
  stroke also adds it. A correct review clears it from that list.
- **Reset practice** asks for confirmation. It clears the practice
  position, completed cards and review list. It keeps your outfit,
  daily date and book position.

| Practice set | Writing and listening |
|---|---|
| ![Character search and progress](course/characters.png) | ![Character practice with Bao](course/practice.png) |

See [character practice on Linux](course/linux-practice.png) in the
standard desktop window. Bao marks the [end of the set](course/set-complete.png)
after you complete all 1,604 characters.

The app stores progress on this device. A browser can block local
storage for a file. In that case the app shows a warning. A new copy
of the HTML file can have different storage. The app does not save
your handwriting. See [Privacy](../internal/mandarin/Privacy.txt).

## Build and test

Start at the repository root with Node 22 and Python 3.12. The build
checks the book order, character set, stroke data and recording hashes.
It uses the [files in this checkout](../internal/mandarin/README.md).
It does not read a local recording session. The output directories
`.cache/internal` and `.cache/store` are separate.

```sh
node tools/check.mjs --check
node tools/check-say.mjs
node tools/check-internal.mjs
python3 tools/prepare-internal.py
node tools/export-lessons.mjs offline
```

For the Android build, use JDK 17, Android SDK 36 and Gradle 8.11.1.
Gradle runs the asset preparation steps. Keep production credentials
out of the test environment. Use the release variant for the full book. The store variant is a separate daily-only build.

```sh
(cd android && gradle testReleaseUnitTest testStoreUnitTest lintDebug lintStore \
    assembleDebug assembleRelease bundleRelease assembleStore bundleStore)
apk=android/app/build/outputs/apk/debug/app-debug.apk
python3 tools/check-apk.py "$apk"
python3 tools/check-apk.py android/app/build/outputs/bundle/release/app-release.aab
python3 tools/check-apk.py --store android/app/build/outputs/apk/store/app-store-unsigned.apk
python3 tools/check-apk.py --store android/app/build/outputs/bundle/store/app-store.aab
```

Install Python Playwright and Chromium for the browser checks. These
tests read the Android assets through the Android JavaScript adapter
or open a standalone HTML document in an offline browser context.
They do not start an Android device. The default HTML check supplies
the file contents at a test URL in the offline browser. Add `--file-url`
to the `--offline` command to open the file directly. Some managed browsers block local files.

```sh
python3 tools/test-course.py --apk "$apk" --all-cards --screens .cache/course-screens
python3 tools/test-course.py --offline offline/Dazibao-Bao.html
python3 tools/test-lesson-ui.py --apk "$apk" --all-audio
python3 tools/test-offline.py offline --all-audio
```

Use a fresh English-language Android emulator for the WebView test.
Replace the example emulator serial if necessary.

```sh
adb -s emulator-5554 install "$apk"
adb -s emulator-5554 shell am start -W -n app.dazibao.internal/app.dazibao.QuoteActivity
python3 tools/test-android-store.py --internal emulator-5554 .cache/android-screens
```

For desktop, install Rust stable and the
[Tauri prerequisites](https://v2.tauri.app/start/prerequisites/).
The full course uses the default configuration.

On Ubuntu, install the audio components before you build an AppImage.
Run the next steps in the same shell. The staging command selects the
GStreamer modules for WebKit and Bao's Opus recordings.

```sh
sudo apt-get install gstreamer1.0-tools gstreamer1.0-plugins-base \
  gstreamer1.0-plugins-good gstreamer1.0-plugins-bad
media=$(mktemp -d)
bash tools/appimage-audio.sh stage "$media/bao"
export GSTREAMER_PLUGINS_DIR="$media/bao/plugins"
export GSTREAMER_HELPERS_DIR="$media/bao/helpers"
```

Build and test the desktop app.

```sh
(cd desktop && npx --yes @tauri-apps/cli@2.13.0 icon ../icons/dazibao.svg)
(cd desktop/src-tauri && cargo test --locked && cargo test --locked --features store)
(cd desktop && npx --yes @tauri-apps/cli@2.13.0 build -- --locked)
```

Run `python3 tools/check-internal-desktop.py DIRECTORY` on the unpacked
internal installation. This checks the book and both audio formats.
On Linux, also check the AppImage. The command below uses the audio
modules in the image to decode the first lesson. Use `store` in place
of `internal` to check the store edition.

```sh
bash tools/appimage-audio.sh internal desktop/src-tauri/target/release/bundle/appimage/*.AppImage
```

Open the AppImage and listen to a line at both speeds with Class on
and off. The decoding test does not check the sound from the speakers.

English read-aloud on all platforms requires a local English system
voice. Mandarin character recordings work without a system voice.
The 427 passages include text and character audio. Only the 25 daily
lessons have complete Mandarin line recordings.

The [voice terms](../VOICES.md) permit
non-commercial use only. See [Credits](../CREDITS.md).
