#!/usr/bin/env node
// Check that "Say it" knows every syllable in the daily lessons and the course.
// Check the source table even on a clean checkout, before packaging the course.
// --write also rebuilds docs/say-it.md, the review table of all respellings.
import assert from "node:assert/strict"
import {existsSync, readFileSync, writeFileSync} from "node:fs"
import vm from "node:vm"

const root = new URL("../", import.meta.url)
const read = path => readFileSync(new URL(path, root), "utf8")
const context = {window: {}}
vm.runInNewContext(read("desktop/src/lesson/say.js"), context)
const Say = context.window.Say

const lessons = JSON.parse(read("desktop/src/lesson/lessons.json"))
const plain = py => py.normalize("NFD").replace(/[\u0300\u0301\u0304\u030c]/g, "").normalize("NFC").toLowerCase()
const seen = new Map()            // syllable without tone -> {sound, tips, examples}
const failures = []
function add(pinyin, heard, where, ch) {
  const result = Say.spell(pinyin, heard)
  if (!result) { failures.push(where + " " + ch + " " + pinyin); return }
  assert.ok(result.tips.length, "Missing sound tip for " + pinyin)
  for (const tip of result.tips) assert.ok(Say.tips[tip], "Unknown tip " + tip)
  assert.ok(Say.tones[result.tone], where + ": unknown tone " + result.tone)
  if (heard !== undefined) assert.equal(result.tone, heard, where + " " + pinyin)
  assert.match(result.sound, /^[a-z]+$/, where + " " + pinyin)
  const key = plain(pinyin)
  const entry = seen.get(key) || {sound: Say.spell(key).sound, tips: result.tips, examples: []}
  assert.equal(result.sound, entry.sound, pinyin)
  if (entry.examples.length < 3 && !entry.examples.includes(ch)) entry.examples.push(ch)
  seen.set(key, entry)
}
let lessonSyllables = 0
for (const [id, line] of Object.entries(lessons)) {
  for (const t of line) {
    assert.equal(Say.spell(t.py)?.tone, t.tone, id + " " + t.py)
    assert.equal(Say.spell(t.solo)?.tone, Number(t.audio.at(-1)), id + " " + t.solo)
    add(t.py, t.spoken, id, t.ch)
    add(t.solo, undefined, id, t.ch)
    lessonSyllables++
  }
}

// The tone of a syllable can change in a phrase. Zero is a real override,
// e.g. the middle syllable of 吃一吃. The card keeps its standalone tone.
assert.deepEqual(lessons.q03.map(t => Say.words(Say.spell(t.py, t.spoken))),
  ["way, drops", "run, goes up", "meen, goes up", "foo, goes up", "woo, drops"])
for (const [py, tone, heard] of [["hǎo",3,2], ["bù",4,2], ["yī",1,0]]) {
  assert.equal(Say.spell(py).tone, tone)
  assert.equal(Say.spell(py, heard).tone, heard)
}
for (const [py, sound] of [["shì","shir"], ["xí","shee"], ["ér","er"], ["pō","pwaw"],
  ["lù","loo"], ["lǜ","lyoo"], ["nüè","nyweh"], ["xué","shyweh"], ["jiǔ","jyoh"], ["tuì","tway"]]) {
  assert.equal(Say.spell(py).sound, sound, py)
  assert.deepEqual(Say.spell(py.normalize("NFD").toUpperCase()), Say.spell(py))
}

const readings = read("internal/mandarin/readings.tsv").trimEnd().split(/\r?\n/).slice(1)
const source = new Set()
const characters = new Set()
for (const row of readings) {
  const [ch, token] = row.split("\t")
  assert.match(token, /^[a-z]+[0-4]$/)
  const py = token.slice(0, -1).replace("v", "ü")
  add(py, Number(token.at(-1)), "card", ch)
  characters.add(ch)
  source.add(ch + token)
}
assert.equal(source.size, readings.length, "Duplicate card reading")
assert.equal(source.size, 1662)
assert.equal(characters.size, 1604)
const coursePath = new URL(".cache/internal/web/lesson/course.json", root)
if (existsSync(coursePath)) {
  const {cards} = JSON.parse(readFileSync(coursePath, "utf8"))
  for (const [ch, readings] of Object.entries(cards)) {
    for (const {py} of readings) {
      const token = plain(py).replace("ü","v") + Say.spell(py)?.tone
      assert.ok(source.delete(ch + token), "Check the prepared course reading for " + ch + " " + py)
      add(py, undefined, "prepared card", ch)
    }
  }
  assert.equal(source.size, 0, "Missing prepared readings. Run python3 tools/prepare-internal.py")
}
if (failures.length) {
  console.error("Say it cannot spell:\n" + failures.join("\n"))
  process.exit(1)
}

function guide() {
  const rows = [...seen].sort(([a], [b]) => a.localeCompare(b, "en"))
  const tipList = Object.entries(Say.tips).map(([, t]) => "- **" + t.show + "** · " + t.tip)
  const toneList = [1, 2, 3, 4, 0].map(n => Say.tones[n]).map((t, i) =>
    "- **" + (i < 4 ? "Tone " + (i + 1) + " · " : "") + t.name + "** · " + t.tip)
  return [
    "# Say it",
    "",
    "In English, the daily lesson tiles and the character cards show simple English",
    "sound-alikes with a tone shape. Select **ABC Say it** to show the pinyin again.",
    "The gold **?** opens the tips for the syllables on the screen. The respellings",
    "are approximations. Listen to Bao for the real sound. Edit the wording in",
    "`desktop/src/lesson/say.js`, then run `node tools/check-say.mjs --write` to",
    "update this table.",
    "",
    "## Tones",
    "",
    ...toneList,
    "",
    "## Sound tips",
    "",
    ...tipList,
    "",
    "## All " + rows.length + " syllables",
    "",
    "| Pinyin | Say it | Tips | Examples |",
    "|---|---|---|---|",
    ...rows.map(([py, e]) => "| " + py + " | " + e.sound + " | " +
      e.tips.map(t => Say.tips[t].show).join(", ") + " | " + e.examples.join(" ") + " |"),
    ""
  ].join("\n")
}
if (process.argv.includes("--write")) writeFileSync(new URL("docs/say-it.md", root), guide())
else assert.ok(read("docs/say-it.md").replaceAll("\r\n","\n") === guide(),
  "Refresh the reading guide with node tools/check-say.mjs --write")
console.log("ok: Say it spells " + seen.size + " syllables in " + lessonSyllables +
  " lesson tiles and " + readings.length + " card readings")
