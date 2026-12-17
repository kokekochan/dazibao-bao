# Bao

Tap the hanger or the large Bao. Use the arrows to compare the same pose
in all three outfits. Select a picture to wear the outfit.

| Wardrobe name | Outfit |
|---|---|
| Schoolgirl | Navy school uniform, the default |
| Red Guard | Green tunic, red armband and cap with a red star |
| Bao Bao | May ’68 outfit with an open grey herringbone jacket and a burgundy turtleneck |

The black beret and sunglasses work with all three outfits.
Tap either accessory again to take it off.
The choice stays on this device. If the browser blocks storage, the
choice lasts until you close or reload the page.

<img src="bao/character.png" width="320" alt="Bao teaches the four strokes of 心 next to the meaning and pronunciation">
<img src="bao/outfits.png" width="320" alt="Compare the three outfits, glasses, beret and hair clips">

These phone views use the shared Android lesson files in Chromium.
See all 12 poses in [Schoolgirl](bao/schoolgirl-poses.png),
[Red Guard](bao/red-guard-poses.png) and [Bao Bao](bao/may-68-poses.png).

## Reading and rewards

Bao uses the same book pose at normal speed and at 0.7×. The closed,
round and open mouth shapes follow the syllable times in the recording.
In Class, Bao waves one finger on the first beat. She returns to the
welcome pose after playback. The system setting for reduced motion
keeps her pose still.

Finish a daily line to unlock a hair clip. Earlier dates, Slow and Class
count. Each lesson counts once. Single characters and incomplete lines
do not count. On the separate listening page, select a single line.
Automatic Play all does not add progress.

| Different lines | Hair clip |
|---|---|
| 1 | Red star |
| 5 | Mao-Spontex sponge |
| 10 | Red flag |
| 15 | May ’68 megaphone |
| 25 | Golden mango |

![Bao Bao wears each clip in the welcome and reading poses](bao/clips.png)

The sponge is a French pun. *Mao-Spontex* played on *mao-spontanéiste*
and the name of a sponge brand. The megaphone recalls the demonstrations
in France in May 1968. The golden mango refers to the celebrations in
China after Mao gave mangoes to a team of workers in Beijing in August 1968.

If you wore a clip in version 1.0.2 or 1.0.3, Bao wears the clip for the
same level after the update. Your completed lessons still count.

Tap the badge with the new clip to open the wardrobe. You can also tap
the hanger. Select a clip to wear it. The first button removes the clip.
The app saves lesson IDs on the device. A missed day has no effect.
If local storage is unavailable, the current session keeps the choices.
The two standalone HTML files can have separate storage.

## Check the reading pose

The schoolgirl drawing supplies the head, paws and book for all three
reading outfits. The uniform uses a separate collar and sleeves. Only
the green cap comes from the original uniform sheet. A beret replaces
this cap. Compare each outfit with and without the accessories.
At phone size, check that the eyes stay visible above the glasses,
the book meets the footer line and the cuffs leave both paws visible.

## Add a layer to an existing outfit

Use [Bao Bao](../desktop/src/lesson/bao/may-68.svg) as an example.
Give the entry in the wardrobe file a `base` that names a WebP outfit.
Put the clothes in a transparent SVG with the new outfit ID as its name.
Each of the 12 groups uses the matching pose ID and a 512-unit square.
Keep the base face, hair, paws and props visible. Test all poses with
the beret, glasses and a clip. Check sleeve edges and the book at full size.
Use the regular build commands below. The exporter embeds both layers.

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
   Run `node tools/check.mjs --check` and `python3 tools/prepare-store.py`.
   Rebuild the app. Follow the [package tests](course.md#build-and-test).
   Check every pose at phone size and test the saved choice after a restart.
