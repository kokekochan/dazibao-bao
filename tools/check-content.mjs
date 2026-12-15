#!/usr/bin/env node
// Check every playable recording against the lesson or the course that uses it.
import { createHash } from "node:crypto"
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const args = process.argv.slice(2)
const standard = join(root, ".cache/internal")
let internal = !args.length && existsSync(standard) ? standard : null
if (args[0] === "--internal") {
  args.shift()
  internal = args.shift() || standard
}
const lessonsOnly = args[0] === "--lessons-only"
if (lessonsOnly) args.shift()
let audioDir = join(internal || root, "audio")
if (!internal && args.length === 2 && args[0] === "--audio-dir") {
  audioDir = args[1]
  args.length = 0
}
if (args.length || (internal && lessonsOnly))
  throw Error("Usage: check-content.mjs --internal [DIR] | [--lessons-only] [--audio-dir PATH]")
const ids = new Set()
const quotes = JSON.parse(readFileSync(join(root, "quotes/quotes.json"), "utf8"))
const lessons = JSON.parse(readFileSync(join(root, "desktop/src/lesson/lessons.json"), "utf8"))
const times = JSON.parse(readFileSync(join(audioDir, "lesson-times.json"), "utf8"))
for (const q of quotes.quotes) {
  ids.add(q.id)
  ids.add("g"+q.id)
  const tiles = lessons[q.id]
  const timing = times[q.id]
  if (timing?.cues?.length !== tiles.length) throw Error("Missing timing: "+q.id)
  let end = 0
  for (const [i, [a,b,tone]] of timing.cues.entries()) {
    if (!Number.isFinite(a) || !Number.isFinite(b) || a < end || a >= b || tone !== tiles[i].spoken)
      throw Error("Unexpected timing or tone in "+q.id)
    end = b
  }
  for (const tile of tiles) ids.add(tile.audio)
}
for (const id of ids) {
  if (id.startsWith("g")) continue
  const take = times[id]
  if (take?.voice !== "Yining-Tianning-2024.05.15" || !/^[0-9a-f]{64}$/.test(take?.hash))
    throw Error("Missing or stale voice data for "+id)
  if (id.startsWith("u") && (take.cues.length !== 1 || take.cues[0][2] !== Number(id.at(-1))))
    throw Error("Wrong citation tone for "+id)
}
for (const id of Object.keys(times)) {
  if (!ids.has(id) || id.startsWith("g")) throw Error("Unexpected timing entry for "+id)
}

const syllables = new Map()
if (internal) {
  const load = path => JSON.parse(readFileSync(path, "utf8"))
  const course = load(join(internal,"web/lesson/course.json"))
  const reader = load(join(internal,"book/book.json"))
  const receipts = load(join(root,"internal/mandarin/voices.json"))
  const daily = new Map(Object.values(lessons).flat().map(t => [t.audio,t.solo]))
  if (reader.chapters.length !== 33 || course.chapters.length !== 33 ||
      Object.keys(course.cards).length !== 1604) throw Error("Incomplete course")
  let count = 0
  for (const [i,c] of course.chapters.entries()) {
    const r = reader.chapters[i]
    if (r.n !== c.n || r.title !== c.enTitle || r.quotes.length !== c.quotes.length)
      throw Error("English chapter mismatch: "+c.n)
    for (const [j,q] of c.quotes.entries()) {
      const current = r.quotes[j]
      if (current.id !== q.id || current.text !== q.en.text || current.source !== q.en.source)
        throw Error("English reader mismatch: "+q.id)
      count++
    }
  }
  if (count !== 427) throw Error("Incomplete English reader")
  // Recover the numbered syllable independently from the displayed pinyin.
  const accents = ["\u0304","\u0301","\u030c","\u0300"]
  for (const [ch, readings] of Object.entries(course.cards)) for (const {py,audio} of readings) {
    if (daily.get(audio) === py) continue
    const normalized = py.normalize("NFD").replace("u\u0308", "v")
    const tone = accents.findIndex(mark => normalized.includes(mark)) + 1
    const token = normalized.replace(/\p{M}/gu,"") + tone
    const take = receipts[token]
    if (audio !== "s"+token || take?.cues?.[0]?.[2] !== tone)
      throw Error("Wrong reading: "+ch+" "+py+" "+audio)
    ids.add(audio)
    syllables.set(audio,take)
  }
  if (syllables.size !== Object.keys(receipts).length) throw Error("Unused syllable recording")
} else if (!lessonsOnly) {
  // Legacy English recording sessions use the earlier reader's IDs.
  const bookPath = join(root, "book/book.json")
  if (!existsSync(bookPath)) {
    console.error("book/book.json is missing; run tools/import-book.py first")
    process.exit(1)
  }
  const book = JSON.parse(readFileSync(bookPath, "utf8"))
  if (!Array.isArray(book.chapters) || book.chapters.length !== 33) {
    console.error("book/book.json does not contain the expected 33 chapters")
    process.exit(1)
  }
  for (const chapter of book.chapters) for (const q of chapter.quotes || []) ids.add(q.id)
}

// A cached folder can also contain discarded takes. Keep them out of the app.
for (const file of readdirSync(audioDir)) {
  if (!/\.(m4a|opus|wav|flac|mp3|ogg)$/i.test(file)) continue
  const match = /^([a-z0-9]+)\.(opus|m4a)$/.exec(file)
  if (match && (ids.has(match[1]) || (lessonsOnly && /^c\d+q\d+$/.test(match[1])))) continue
  throw Error("Unexpected recording in audio/"+file)
}
const missing = []
for (const id of [...ids].sort()) {
  for (const ext of ["opus", "m4a"]) {
    const path = join(audioDir, `${id}.${ext}`)
    if (!existsSync(path) || statSync(path).size === 0) {
      missing.push(`audio/${id}.${ext}`)
    } else if (syllables.has(id) || id.startsWith("u") || id.startsWith("q") || id.startsWith("gq")) {
      const take = syllables.get(id) || times[id.startsWith("g") ? id.slice(1) : id]
      const digest = createHash("sha256").update(readFileSync(path)).digest("hex")
      if (digest !== take.files?.[`${id}.${ext}`]) throw Error("Unexpected audio content in "+path)
    }
  }
}
if (missing.length) {
  console.error(`${missing.length} missing or empty recording(s):`)
  console.error(missing.slice(0, 40).map((p) => `  - ${p}`).join("\n"))
  if (missing.length > 40) console.error(`  ... and ${missing.length - 40} more`)
  process.exit(1)
}
console.log(`ok: ${ids.size} audio IDs, ${ids.size * 2} non-empty Opus/AAC recordings`)
