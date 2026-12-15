#!/usr/bin/env node
// Validates quotes/quotes.json, checks the pick against the frozen vectors and
// writes the copies each client builds from. `--vectors` re-freezes the vectors
// (only when the quote count changes, never to make a failing client pass).
// `--check` fails if any generated copy is out of date (used in CI).
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs"
import { checkLessons } from "./check-lessons.mjs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const read = (p) => readFileSync(join(root, p), "utf8")
const pickSource = read("quotes/pick.js")
const pick = new Function(pickSource + "\nreturn { dayNumber, indexForDay, languageFor, textIn }")()
const data = JSON.parse(read("quotes/quotes.json"))
const ui = JSON.parse(read("quotes/ui.json"))
const errors = []

// 1. The data.
const langs = data.languages
if (langs.join(",") !== "zh,en") errors.push("the active languages must be zh and en")
if (Object.keys(ui).some(l => !langs.includes(l))) errors.push("ui.json has an inactive language")
const ids = new Set()
for (const q of data.quotes) {
  const where = q.id || "(no id)"
  if (!/^q\d{2,}$/.test(q.id || "")) errors.push(`${where}: id must look like q01`)
  if (ids.has(q.id)) errors.push(`${where}: duplicate id`)
  ids.add(q.id)
  for (const key of ["zh", "pinyin"]) if (!q[key] || !q[key].trim()) errors.push(`${where}: missing ${key}`)
  if (!q.source || !q.source.zh || !q.source.en || !(q.source.year > 1900 && q.source.year < 1977))
    errors.push(`${where}: source needs zh, en and a year 1900-1976`)
  if (Object.keys(q.tr || {}).some(l => !langs.slice(1).includes(l))) errors.push(`${where}: inactive translation`)
  for (const l of langs.slice(1)) {
    const t = q.tr && q.tr[l]
    if (!t || !t.trim()) errors.push(`${where}: missing ${l} translation`)
    else if (t.length > 160) errors.push(`${where}: ${l} translation longer than 160 characters`)
    else if (/[<>]/.test(t)) errors.push(`${where}: ${l} translation contains < or >`)
  }
  if (q.zh.length > 40) errors.push(`${where}: Chinese text longer than 40 characters (the start banner shows it vertically)`)
}
for (const l of langs) {
  if (!ui[l]) { errors.push(`ui.json: missing language ${l}`); continue }
  for (const k of Object.keys(ui.en)) if (!ui[l][k] || !ui[l][k].trim()) errors.push(`ui.json: ${l} is missing ${k}`)
}
const bookPath = join(root, "book/book.json")
if (existsSync(bookPath)) {
  const book = JSON.parse(readFileSync(bookPath, "utf8"))
  const ids = new Set()
  if (!Array.isArray(book.chapters) || book.chapters.length !== 33) errors.push("book.json: expected 33 chapters")
  for (const c of book.chapters || []) for (const q of c.quotes || []) {
    if (!/^c\d{2}q\d{2,3}$/.test(q.id) || ids.has(q.id)) errors.push(`book.json: bad or duplicate id ${q.id}`)
    ids.add(q.id)
    if (/[<>]/.test(q.text + q.source)) errors.push(`book.json: ${q.id} contains markup`)
  }
}
checkLessons(data.quotes)
const count = data.quotes.length
if (count < 2) errors.push("need at least two quotes")

// 2. The pick, against frozen vectors.
const vectorDates = ["1970-01-01", "1999-12-31", "2000-02-29", "2024-03-10", "2026-01-01", "2026-12-12", "2026-12-13",
  "2027-06-30", "2030-10-01", "2038-01-19", "2050-07-04", "2099-12-31"]
const vectorsPath = join(root, "quotes/vectors.json")
const freshVectors = {
  count,
  cases: vectorDates.map((date) => {
    const [y, m, d] = date.split("-").map(Number)
    const day = pick.dayNumber(new Date(y, m - 1, d, 12))
    return { date, day, index: pick.indexForDay(day, count) }
  }),
}
if (process.argv.includes("--vectors") || !existsSync(vectorsPath)) {
  writeFileSync(vectorsPath, JSON.stringify(freshVectors, null, 2) + "\n")
  console.log("froze quotes/vectors.json")
}
const vectors = JSON.parse(readFileSync(vectorsPath, "utf8"))
if (vectors.count !== count) errors.push(`vectors are for ${vectors.count} quotes, data has ${count}: run with --vectors`)
for (const c of vectors.cases) {
  const [y, m, d] = c.date.split("-").map(Number)
  const day = pick.dayNumber(new Date(y, m - 1, d, 12))
  if (day !== c.day) errors.push(`${c.date}: day ${day}, vector says ${c.day}`)
  if (pick.indexForDay(c.day, vectors.count) !== c.index) errors.push(`${c.date}: index differs from vector`)
}
if (pick.languageFor("pt_BR.UTF-8", langs) !== "en" || pick.languageFor("zh-CN", langs) !== "zh" || pick.languageFor("xx", langs) !== "en")
  errors.push("languageFor is broken")

if (errors.length) {
  console.error(errors.map((e) => "  - " + e).join("\n"))
  console.error(`${errors.length} problem(s)`)
  process.exit(1)
}

// 3. Generated copies. QML can't import JSON or ES modules, so the plugin and
// the start menu get one .pragma library file with the data inlined.
const cardKeys = ["today", "previous", "next", "copy", "copied", "play", "stop", "open_book"]
const labels = Object.fromEntries(langs.map(l => [l, Object.fromEntries(cardKeys.map(k => [k, ui[l][k]]))]))
const qml = `.pragma library
// GENERATED by tools/check.mjs from quotes/quotes.json and quotes/pick.js. Do not edit.
var LANGUAGES = ${JSON.stringify(langs)}
var LABELS = ${JSON.stringify(labels)}
var QUOTES = ${JSON.stringify(data.quotes)}

${pickSource}
function forDate(date) {
  var day = dayNumber(date)
  var i = indexForDay(day, QUOTES.length)
  return { index: i, day: day, quote: QUOTES[i] }
}
`
// The shared lesson uses the full ui.js. Only the native reader, widget and
// recovery card need Android resources. Both languages ship in every APK.
const nativeLabels = new Set([
  "open", "widget_label", "tap_hint", "book", "contents", "search", "play", "stop",
  "no_matches", "lesson", "line", "slow", "chorus", "unavailable", "english_voice"
])
const xml = (text) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/'/g, "\\'").replace(/"/g, '\\"')
const androidStrings = (l) => `<?xml version="1.0" encoding="utf-8"?>
<!-- GENERATED by tools/check.mjs from quotes/ui.json. Do not edit. -->
<resources>
${Object.entries(ui[l]).filter(([k]) => nativeLabels.has(k)).map(([k, v]) => `    <string name="${k}">${xml(v)}</string>`).join("\n")}
</resources>
`
const outputs = {
  "omarchy/lucia.dazibao/Quotes.js": qml,
  "desktop/src/ui.js": `// GENERATED by tools/check.mjs from quotes/ui.json. Do not edit.\nwindow.DAZIBAO_UI = ${JSON.stringify(ui)}\n`,
  "android/app/src/main/assets/quotes.json": JSON.stringify(data) + "\n",
  "omarchy/lucia.dazibao/quotes.json": JSON.stringify(data) + "\n",
  // one icon everywhere: the plugin's fallback is the set's own SVG, never a redraw
  "omarchy/lucia.dazibao/dazibao.svg": readFileSync(join(root, "icons/dazibao.svg"), "utf8"),
  "android/app/src/test/resources/vectors.json": JSON.stringify(vectors) + "\n",
}
for (const l of langs) {
  outputs[`omarchy/lucia.dazibao/i18n/${l}.json`] = JSON.stringify(labels[l], null, 2) + "\n"
  outputs[`android/app/src/main/res/values${l === "en" ? "" : "-" + l}/strings_ui.xml`] = androidStrings(l)
}
const checkOnly = process.argv.includes("--check")
let stale = 0
for (const [path, text] of Object.entries(outputs)) {
  const full = join(root, path)
  const current = existsSync(full) ? readFileSync(full, "utf8") : null
  if (current === text) continue
  if (checkOnly) { console.error(`out of date: ${path} (run node tools/check.mjs)`); stale++ }
  else { mkdirSync(dirname(full), { recursive: true }); writeFileSync(full, text); console.log("wrote " + path) }
}
if (stale) process.exit(1)
const today = pick.indexForDay(pick.dayNumber(new Date()), count)
console.log(`ok: ${count} quotes x ${langs.length} languages; today is ${data.quotes[today].id} ${data.quotes[today].zh}`)
