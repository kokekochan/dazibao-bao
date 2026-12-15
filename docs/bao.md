# Bao

Select **Outfits** or tap Bao. Use the arrows to compare the same pose
in each outfit. Select a picture to wear the outfit. The first outfit,
**Schoolgirl**, is the default. **Red Guard** keeps the green uniform.
The choice stays on this device. If the browser blocks storage, the
choice lasts until you close or reload the page.

<img src="bao/character.png" width="320" alt="Bao teaches the four strokes of 心 next to the meaning and pronunciation">
<img src="bao/outfits.png" width="320" alt="Compare Schoolgirl and Red Guard side by side">

These phone views use the Android package files in Chromium.
See all 12 poses in [Schoolgirl](bao/schoolgirl-poses.png) and
[Red Guard](bao/red-guard-poses.png).

## Add an outfit

1. Use the [source drawings](../internal/bao/) as the size and crop
   reference. Keep the same hair, ears, eye patches, paws and face.
   Draw the new clothes in each pose. Check the collar, cuffs and hand
   positions in all 12 frames. Keep the background transparent.
2. Make a folder named after the outfit. Use a short ID with lowercase
   letters, digits and hyphens. Start with a letter. Make six RGBA PNG
   strips. Each strip has two equal squares, left to right. The original
   strips are 1774 × 887 pixels. The minimum size is 1024 × 512 pixels.

| Strip | Left | Right |
|---|---|---|
| 01.png | Welcome | Reading |
| 02.png | Slow reading | Leading the class |
| 03.png | Copied | Pronunciation |
| 04.png | Stroke order | Writing |
| 05.png | Try again | Correct stroke |
| 06.png | Character complete | End of line |

3. Use Node.js and ImageMagick 7 to pack the strips. This command
   rebuilds the Schoolgirl sheet. Use your new ID and folder to add a set.

```sh
node tools/pack-bao.mjs schoolgirl internal/bao/schoolgirl
```

4. Append an entry with `id`, `en` and `zh` to `outfits` in
   [wardrobe.json](../desktop/src/lesson/bao/wardrobe.json).
   Keep the pose order. The app reads 512-pixel squares across four
   columns and three rows. The picker, offline export and package build
   read the list from this file.
5. Record the source and usage rights in [CREDITS.md](../CREDITS.md).
   Run `node tools/check.mjs --check` and `python3 tools/prepare-internal.py`.
   Rebuild the app. Follow the [package tests](course.md#build-and-test).
   Check every pose at phone size and test the saved choice after a restart.
