#!/usr/bin/env node
// Count the bilingual source independently of the frozen set of daily lessons.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {resolve} from "node:path"

const read = file => JSON.parse(readFileSync(file, "utf8"))
const book = read(new URL("../internal/mandarin/quotations.json", import.meta.url))
const cards = read(new URL("../desktop/src/lesson/characters.json", import.meta.url))
const ids = new Set()
const englishIds = new Set()
const splits = []
const passages = []
const pad = n => String(n).padStart(2, "0")
assert.equal(book.chapters.length, 33)
for (const [i, chapter] of book.chapters.entries()) {
  assert.equal(chapter.n, i+1)
  assert.ok(chapter.enTitle && chapter.zhTitle && chapter.quotes.length)
  for (const [j, q] of chapter.quotes.entries()) {
    assert.equal(q.id, "c"+pad(i+1)+"q"+pad(j+1))
    assert.ok(!ids.has(q.id))
    ids.add(q.id)
    assert.match(q.firstImportId, /^c\d{2}q\d{2}$/)
    if (englishIds.has(q.firstImportId)) splits.push([q.id, q.firstImportId])
    englishIds.add(q.firstImportId)
    for (const row of [q.zh, q.en]) {
      assert.ok(row.text.trim() && row.source.trim() && Number.isInteger(row.page) &&
        row.page >= 23 && row.page <= 608, q.id)
    }
    passages.push(q.zh.text)
  }
}
const han = passages.join("").match(/\p{Unified_Ideograph}/gu)
const inBook = new Set(han)
const all = new Set([...inBook, ...Object.keys(cards)])
assert.equal(englishIds.size, 425)
assert.deepEqual(splits, [["c04q10","c04q09"],["c22q05","c22q04"]])
assert.deepEqual([ids.size, han.length, inBook.size, all.size], [427,50924,1597,1604])
assert.equal(Object.keys(cards).filter(ch => !inBook.has(ch)).sort().join(""), "攀星桑沧燎登驻")
console.log("33 chapters, 427 ordered pairs, 50,924 Han characters in the text, 1,597 distinct, 1,604 with daily lessons")
if (process.argv[2]) {
  const dir = resolve(process.argv[2], "hanzi-writer-data")
  assert.equal(read(resolve(dir, "package.json")).version, "2.0.1")
  for (const ch of all) {
    const {strokes,medians} = read(resolve(dir, ch+".json"))
    assert.ok(strokes.length && strokes.length === medians.length, ch)
    assert.ok(strokes.every(d => d.length) && medians.every(points => points.length), ch)
  }
  console.log("Stroke paths and medians found for every character in hanzi-writer-data 2.0.1")
}
