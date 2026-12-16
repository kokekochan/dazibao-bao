#!/usr/bin/env node
// Save the offline listening page and the full lesson as standalone HTML files.
// The export reads the final recordings. It never needs a voice model or a server.
import { execFileSync } from "node:child_process"
import { createHash } from "node:crypto"
import { mkdirSync, readFileSync, readdirSync, renameSync, writeFileSync } from "node:fs"
import { join, resolve } from "node:path"
import { fileURLToPath } from "node:url"

const root = fileURLToPath(new URL("../", import.meta.url))
const templates = join(root, "tools/offline")
const args = process.argv.slice(2)
const pages = args.filter(a => a !== "--readings-only")
if (args.includes("--help") || pages.length > 1 || pages.some(a => a.startsWith("-"))) {
  console.log("Usage: node tools/export-lessons.mjs [--readings-only] [output-directory]")
  process.exit(args.includes("--help") ? 0 : 1)
}
const out = resolve(pages[0] ?? join(root, ".cache/private-pages"))
const text = path => readFileSync(path, "utf8").replaceAll("\r\n", "\n")
const json = path => JSON.parse(text(path))
const b64 = path => readFileSync(path).toString("base64")
const payload = data => JSON.stringify(data).replaceAll("<", "\\u003c")
const signature = js => "'sha256-" + createHash("sha256").update(js).digest("base64") + "'"
const policy = scripts => "default-src 'none'; object-src 'none'; connect-src 'none'; base-uri 'none'; script-src " +
  scripts.map(signature).join(" ") + "; img-src data:; media-src blob:; style-src 'unsafe-inline'"

// Share the package checks with Android and desktop. Never pick up recordings
// or a book from the developer's local work in progress.
const readingsOnly = args.includes("--readings-only")
const target = readingsOnly ? "store" : "internal"
const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3")
execFileSync(python, ["tools/prepare-" + target + ".py"], {cwd:root, stdio:"inherit"})
const stage = join(root, ".cache", target)
const src = join(stage, "web")
const lesson = join(src, "lesson")
const quotes = json(join(root, "quotes/quotes.json"))
const lines = json(join(lesson, "lessons.json"))
const times = json(join(lesson, "times.json"))
const clips = {}
const rows = quotes.quotes.map(q => ({
  key:q.id, en:q.tr.en, zh:q.zh, py:q.pinyin, tiles:lines[q.id], cues:times[q.id].cues
}))
const keys = new Set(rows.flatMap(r => [r.key, "g"+r.key, ...r.tiles.map(t => t.audio)]))
function loadClip(key) {
  if (!/^(?:g?q\d+|u[0-9a-f]+|s[a-z]{1,6}[0-4])$/.test(key)) throw Error("Unexpected clip ID " + key)
  if (Object.hasOwn(clips,key)) return
  clips[key] = {}
  for (const ext of ["opus","m4a"]) clips[key][ext] = b64(join(stage, "audio", key+"."+ext))
}
for (const key of [...keys].sort()) loadClip(key)
const paper = b64(join(lesson,"paper.svg"))
const wardrobe = json(join(lesson,"bao/wardrobe.json"))
for (const item of wardrobe.outfits) {
  if (item.base) {
    item.overlay = "data:image/svg+xml;base64," + b64(join(lesson,"bao",item.id+".svg"))
    continue
  }
  item.image = "data:image/webp;base64," + b64(join(lesson,"bao",item.id+".webp"))
}
// Bao tears the outfit picker with torn.js, so the two always travel together.
const baoScript = text(join(lesson,"torn.js")) + "\n" + text(join(lesson,"bao.js"))
const baoStyle = text(join(lesson,"bao.css"))

function listeningPage() {
  const html = text(join(templates, "readings.html"))
    .replace("{{bao.css}}", () => baoStyle).replace("{{bao.js}}", () => baoScript)
  const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(match => match[1])
  if (scripts.length !== 1) throw Error("Check the listening page script")
  const credits = text(join(lesson,"licenses/Bao.txt"))
    .replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;")
  const ui = json(join(root, "quotes/ui.json")).en
  const values = {"paper.svg":paper, credits, policy:policy(scripts),
                  payload:payload({quotes:rows,clips,wardrobe,ui})}
  return html.replace(/\{\{([a-z.]+)\}\}/g, (_, key) => {
    if (!Object.hasOwn(values, key)) throw Error("Unknown placeholder " + key)
    return values[key]
  })
}

// These are the only desktop integration points the offline page replaces.
// Fail if a future desktop edit removes or duplicates one of them.
function substitute(source, before, after) {
  if (source.split(before).length !== 2) throw Error("Check the desktop adapter for " + before)
  return source.replace(before, () => after)
}

function fullPage() {
  const book = json(join(stage,"book/book.json"))
  if (book.chapters?.length !== 33) throw Error("The English book needs all 33 chapters")
  const files = {"lessons.json":lines, "times.json":times, "bao/wardrobe.json":wardrobe}
  for (const name of ["characters.json","meanings.json","course.json"]) files[name] = json(join(lesson,name))
  for (const [ch, readings] of Object.entries(files["course.json"].cards)) {
    for (const reading of readings) loadClip(reading.audio)
    const name = "strokes/"+ch+".json"
    files[name] = json(join(lesson,name))
  }
  for (const file of readdirSync(join(lesson,"licenses")).sort()) {
    if (file.endsWith(".txt")) files["licenses/"+file] = text(join(lesson,"licenses",file))
  }
  let css = [text(join(src,"card.css")), baoStyle, text(join(lesson,"lesson.css")),
             text(join(lesson,"course.css"))].join("\n")
  css = substitute(css, "url('paper.svg')", "url('data:image/svg+xml;base64,"+paper+"')")
  css += "\n#close{display:none}.press {height:100dvh}#card{max-width:920px;margin:auto}body{background:var(--bg)}"
  const loader = [
    "  const base = new URL('lesson/',document.baseURI)",
    "  const fetch = async url => {",
    "    const name=decodeURIComponent(url.href.slice(base.href.length))",
    "    if(!Object.hasOwn(pack.files,name)) throw new Error('Missing local file '+name)",
    "    const value=pack.files[name]",
    "    return {ok:true, text:async()=>value, json:async()=>value}",
    "  }"
  ].join("\n")
  const reader = substitute(text(join(lesson,"lesson.js")),
    "  const base = new URL('.', document.currentScript.src)", loader)
  let card = text(join(src,"card.js"))
  const start = card.indexOf("const $ =")
  if (start < 0) throw Error("The desktop imports have changed")
  card = card.slice(start)
  card = substitute(card, "const win = getCurrentWindow()",
    'const win = {hide(){if (view === "book") show("today")}}')
  card = substitute(card, 'book:()=>show("book"), close:hide,', 'book:()=>show("book"),')
  const scripts = [
    text(join(root,"quotes/pick.js")), text(join(src,"ui.js")),
    text(join(lesson,"vendor/hanzi-writer.min.js")),
    text(join(templates,"host.js")), text(join(lesson,"say.js")), baoScript, text(join(lesson,"course.js")), reader, card
  ].map(s => s.replaceAll("</script","<\\/script"))
  const body = text(join(src,"index.html")).match(/<body>([\s\S]*?)<\/body>/)?.[1]
  if (!body) throw Error("Check the desktop page layout")
  return '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">\n' +
    '<meta name="color-scheme" content="light dark">\n' +
    '<meta name="viewport" content="width=device-width, initial-scale=1">\n' +
    '<title>Dazibao 大字报 · Bao</title>\n' +
    '<meta http-equiv="Content-Security-Policy" content="' + policy(scripts) + '">\n' +
    '<style>' + css + '</style></head>\n<body>' + body +
    '<script id="payload" type="application/json">' + payload({files,audio:clips,quotes,book}) + '</script>\n' +
    scripts.map(js => '<script>' + js + '</script>').join("\n") + '\n</body></html>\n'
}

const output = {"Bao-readings.html":listeningPage()}
if (!readingsOnly) output["Dazibao-Bao.html"] = fullPage()
mkdirSync(out, {recursive:true})
for (const [name, html] of Object.entries(output)) {
  const file = join(out,name)
  const tmp = file + "." + process.pid + ".tmp"
  writeFileSync(tmp, html, {mode:0o600, flag:"wx"})
  renameSync(tmp, file)
  const count = name === "Bao-readings.html" ? keys.size : Object.keys(clips).length
  console.log(file, rows.length, "daily lessons,", count, "recordings")
}
