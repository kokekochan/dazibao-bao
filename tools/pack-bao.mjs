#!/usr/bin/env node
// Pack six transparent two-pose strips into one offline, 4 × 3 WebP.
import {execFileSync} from "node:child_process"
import {readFileSync, writeFileSync} from "node:fs"
import {resolve} from "node:path"

const [id, folder] = process.argv.slice(2)
if (!/^[a-z][a-z0-9-]*$/.test(id ?? "") || !folder || process.argv.length !== 4) {
  throw Error("Usage: node tools/pack-bao.mjs OUTFIT-ID DIRECTORY-WITH-01-TO-06-PNG")
}
const strips = Array.from({length:6}, (_, i) => resolve(folder, `0${i+1}.png`))
for (const path of strips) {
  const png = readFileSync(path)
  if (png.length < 26 || png.readUInt32BE(0) !== 0x89504e47 || png[25] !== 6 ||
      png.readUInt32BE(20) < 512 || png.readUInt32BE(16) !== 2 * png.readUInt32BE(20)) {
    throw Error(`Expected a 2:1 RGBA PNG of at least 1024 × 512 pixels in ${path}`)
  }
}
const rows = []
for (let i=0; i<strips.length; i+=2) {
  rows.push("(", strips[i], strips[i+1], "-resize", "1024x512", "+append", ")")
}
// Quantise the flat fills to Bao's print colours before encoding. Leave
// the alpha channel, edge blends, highlights and other outfit colours intact.
const inks = [
  ["110e0b",2], ["1d1f30",3], ["2f2622",4.8],
  ["fbf2e7",2.3], ["f52222",3.2], ["104c25",3.8]
]
const palette = inks.flatMap(([hex, tolerance]) =>
  ["-fuzz", tolerance+"%", "-fill", "#"+hex, "-opaque", "#"+hex])
const sheet = execFileSync("magick", [...rows, "-append", "-channel", "RGB", ...palette,
  "+channel", "-strip", "-quality", "94",
  "-define", "webp:method=4", "-define", "webp:use-sharp-yuv=true", "webp:-"],
  {maxBuffer: 8 * 1024 * 1024})
const dest = new URL(`../desktop/src/lesson/bao/${id}.webp`, import.meta.url)
writeFileSync(dest, sheet)
console.log(`${dest.pathname} · ${sheet.length} bytes`)
