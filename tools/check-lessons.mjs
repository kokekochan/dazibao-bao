import {readFileSync, existsSync} from "node:fs"
import assert from "node:assert/strict"

const root = new URL("../desktop/src/lesson/", import.meta.url)
const read = name => JSON.parse(readFileSync(new URL(name + ".json", root), "utf8"))
const tones = ["āēīōūǖ","áéíóúǘ","ǎěǐǒǔǚ","àèìòùǜ"]
const tone = s => tones.findIndex(set => [...s.toLowerCase()].some(c => set.includes(c))) + 1

function checkWardrobe() {
  const {outfits, poses} = read("bao/wardrobe")
  assert.equal(outfits[0]?.id, "schoolgirl", "Keep Schoolgirl as the default")
  assert.ok(outfits.some(o => o.id === "red-guard"))
  assert.deepEqual(poses.map(p => p.id), ["welcome","read","slow","class","copy","speak",
    "teach","write","retry","correct","complete","smile"])
  assert.equal(new Set(outfits.map(o => o.id)).size, outfits.length, "Duplicate outfit")
  for (const item of [...outfits,...poses]) {
    assert.match(item.id, /^[a-z][a-z0-9-]*$/)
    assert.ok(item.en?.trim() && item.zh?.trim(), item.id+" needs both labels")
    assert.ok(!("image" in item), "Image data belongs only in offline exports")
  }
  for (const {id,base} of outfits) {
    if (base) {
      assert.ok(outfits.some(o=>o.id===base && !o.base), id+" needs a base outfit")
      const drawing = readFileSync(new URL("bao/"+id+".svg",root),"utf8")
      assert.ok(drawing.includes('viewBox="0 0 2048 1536"'),id)
      poses.forEach((p,i)=>assert.ok(drawing.includes('id="'+p.id+'" transform="translate('+
        (i%4)*512+' '+Math.floor(i/4)*512+')"'),id+" missing "+p.id))
      continue
    }
    const sheet = readFileSync(new URL("bao/"+id+".webp",root))
    // The encoder writes one transparent VP8X canvas, never an animated WebP.
    assert.equal(sheet.toString("ascii",8,16), "WEBPVP8X", id)
    assert.equal(sheet.readUInt32LE(4), sheet.length-8, id)
    assert.equal(sheet[20] & 0x12, 0x10, id)
    assert.equal(sheet.readUIntLE(24,3)+1, 2048, id)
    assert.equal(sheet.readUIntLE(27,3)+1, 1536, id)
  }
  console.log(`ok: ${outfits.length} Bao outfits, ${poses.length} poses each`)
}

export function checkLessons(quotes) {
  checkWardrobe()
  const lines = read("lessons"), chars = read("characters"), meanings = read("meanings")
  assert.deepEqual(Object.keys(lines), quotes.map(q=>q.id))
  const ids = new Set(), distinct = new Set()
  let count = 0
  for (const q of quotes) {
    const tiles = lines[q.id], words = []
    assert.equal(tiles.map(t=>t.ch+t.mark).join(""),q.zh,q.id)
    assert.equal(tiles.length,q.zh.match(/\p{Unified_Ideograph}/gu).length,q.id)
    for (const t of tiles) {
      count++
      assert.match(t.py,/^\p{Letter}+$/u)
      assert.equal(t.tone,tone(t.py))
      assert.ok(Number.isInteger(t.spoken) && t.spoken>=0 && t.spoken<=4)
      assert.equal(t.audio,"u"+t.ch.codePointAt(0).toString(16)+tone(t.solo))
      assert.ok(meanings[t.audio],t.ch)
      ids.add(t.audio)
      words[t.word] = (words[t.word]||"")+t.py
      if (!distinct.has(t.ch)) {
        const {strokes, medians} = read("strokes/"+t.ch)
        assert.ok(chars[t.ch].radical && strokes.length)
        assert.equal(strokes.length,chars[t.ch].count)
        assert.equal(strokes.length,medians.length)
        distinct.add(t.ch)
      }
    }
    assert.equal(words.join(" "),q.pinyin.replace(/[',]/g,""),q.id)
  }
  assert.deepEqual([count,distinct.size,ids.size],[296,173,174])
  assert.deepEqual(lines.q03.map(t=>t.spoken),[4,2,2,2,4])
  assert.deepEqual(lines.q09.slice(0,2).map(t=>t.spoken),[2,3])
  assert.equal(lines.q06[2].spoken,2)
  assert.equal(lines.q04[0].spoken,2)
  assert.ok(existsSync(new URL("vendor/hanzi-writer.min.js",root)))
  console.log('ok: 296 aligned syllables, 173 stroke files, 174 character readings')
}
