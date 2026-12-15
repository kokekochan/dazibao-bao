// The Dazibao card and reader. Everything it shows comes from the Rust side
// (one daily-pick implementation, tested against the shared vectors; the book
// and its recitations bundled as resources); this file only renders.
const { invoke } = window.__TAURI__.core
const { listen } = window.__TAURI__.event
const { getCurrentWindow } = window.__TAURI__.window
const $ = (id) => document.getElementById(id)
const UI = window.DAZIBAO_UI
const win = getCurrentWindow()

let offset = 0
let chosen = null
let shown = null
let view = "today"
let book = undefined       // undefined: not loaded yet; null: this build has no book
let page = { kind: "toc" } // { kind: "toc" } | { kind: "chapter", n } | { kind: "search", q }

const words = () => UI[(shown && shown.lang) || "en"] || UI.en
const el = (tag, cls, text) => {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

// ---- theme ----------------------------------------------------------------
async function applyTheme() {
  const t = await invoke("theme").catch(() => null)
  const root = document.documentElement
  for (const [name, value] of [["--accent", t && t.accent], ["--bg", t && t.background], ["--fg", t && t.foreground]]) {
    if (value) root.style.setProperty(name, value)
    else root.style.removeProperty(name)
  }
  root.classList.toggle("themed", Boolean(t && t.accent))
  root.classList.toggle("omarchy", Boolean(t && t.source === "omarchy"))
}

// ---- reading aloud ----------------------------------------------------------
const voice = $("voice")
const preferred = voice.canPlayType('audio/ogg; codecs="opus"') ? ["opus", "m4a"] : ["m4a", "opus"]
let narration

function stopVoice() {
  if (!narration) return
  const {button} = narration
  narration = null
  window.speechSynthesis.cancel()
  button.classList.remove("playing")
  button.textContent = words().play
}

function englishVoice(voices) {
  const local = voices.find(v=>v.localService && /^en(?:[-_]|$)/i.test(v.lang))
  if (local || !shown?.linuxWebKit) return local
  // WebKitGTK exposes its four built-in CMU Flite voices with localService
  // false and empty URIs. Only accept that exact set on the Linux desktop.
  const flite = ["awb","kal","rms","slt"]
  if (voices.length === flite.length && flite.every(name=>voices.some(v=>
    v.name === name && v.voiceURI === "" && v.lang === "en-US"))) {
    return voices.find(v=>v.name === "slt")
  }
}

// Flite prepares the whole utterance before it can play or stop. Keep the
// wait short on long pages. Prefer a sentence break, then a clause or word.
function spokenParts(text) {
  const parts = []
  while (text.length > 240) {
    const sample = text.slice(0,241)
    const after = punctuation => Math.max(...punctuation.map(p=>sample.lastIndexOf(p+" ")+1))
    let end = after([".","!","?"])
    if (end < 80) end = after([",",";",":"])
    if (end < 80) end = sample.lastIndexOf(" ")
    if (end <= 0) break
    parts.push(text.slice(0,end))
    text = text.slice(end+1)
  }
  return [...parts,text]
}

// The 425 older recordings have different passage boundaries. For this
// edition read the text itself, only with an installed offline English voice.
function playButton(q) {
  const b = el("button", "play", words().play)
  b.setAttribute("aria-live","polite")
  b.onclick = (e) => {
    e.stopPropagation()
    const active = narration?.button === b
    stopVoice()
    if (active) return
    try {
      const synth = window.speechSynthesis
      const local = englishVoice(synth?.getVoices() || [])
      if (!local) { b.textContent = words().english_voice; return }
      const parts = spokenParts(q.text)
      const session = {button:b}
      narration = session
      function failed() {
        if (narration !== session) return
        stopVoice()
        b.textContent = words().unavailable
      }
      function next() {
        if (narration !== session) return
        if (!parts.length) { stopVoice(); return }
        try {
          const line = new SpeechSynthesisUtterance(parts.shift())
          session.line = line
          line.voice = local
          line.lang = local.lang
          line.onend = () => setTimeout(next,0)
          line.onerror = failed
          synth.speak(line)
        } catch { failed() }
      }
      b.classList.add("playing")
      b.textContent = words().stop
      next()
    } catch {
      stopVoice()
      b.textContent = words().unavailable
    }
  }
  return b
}

// ---- today ------------------------------------------------------------------
function sourceLine(q, lang) {
  return lang === "zh" ? `${q.source.zh} ${q.source.year}` : `${q.source.zh} · ${q.source.en}, ${q.source.year}`
}

let request = 0
async function renderToday(route) {
  const id = ++request
  const result = await invoke("quote", { offset, lang: chosen })
  if (id !== request) return
  shown = result
  const {quote:q, lang} = shown
  $("tab-today").textContent = words().lesson
  $("tab-book").textContent = words().book
  $("search").placeholder = words().search
  await Lesson.render({
    ...shown, hasCourse:shown.hasBook !== false, step, book:()=>show("book"), close:hide,
    language(code) { chosen=code; renderToday() },
    copy:()=>invoke("copy",{text:[q.zh,lang==="zh"?q.pinyin:q.tr[lang],"— "+sourceLine(q,lang)].join("\n")}),
    copyPassage:q=>invoke("copy",{text:[q.zh.text,q.en.text,"— "+q.zh.source,"— "+q.en.source].join("\n")}),
    async audio(id) {
      for (const ext of preferred) {
        try {
          const bytes = await invoke("audio",{id,ext})
          return new Blob([bytes],{type:ext==="opus"?"audio/ogg":"audio/mp4"})
        } catch { /* try the other bundled format */ }
      }
      throw Error("No lesson audio")
    }
  }, route)
}

function hide() {
  Lesson.stop()
  stopVoice()
  win.hide()
}

function step(delta) {
  const next = Math.min(0, offset + delta)
  if (next !== offset) { offset = next; stopVoice(); renderToday() }
}

// ---- the book ---------------------------------------------------------------
async function loadBook() {
  if (book === undefined) book = await invoke("book").catch(() => null)
  return book
}

function chapterHeading(c) {
  const h = el("h2")
  h.append(el("span", "n", String(c.n)), el("span", "", c.title))
  return h
}

function quoteBlock(q, where, needle) {
  const box = el("article", "quote")
  const text = el("p")
  if (needle) {
    // highlight matches without ever parsing the text as HTML
    const lower = q.text.toLowerCase()
    let at = 0
    for (let i = lower.indexOf(needle); i >= 0; i = lower.indexOf(needle, at)) {
      text.append(q.text.slice(at, i), el("mark", "", q.text.slice(i, i + needle.length)))
      at = i + needle.length
    }
    text.append(q.text.slice(at))
  } else {
    text.textContent = q.text
  }
  const row = el("div", "row")
  row.append(el("span", "where", where || ""), playButton(q))
  box.append(text)
  if (q.source) box.append(el("p", "src", q.source))
  box.append(row)
  return box
}

async function renderBook() {
  stopVoice()
  const pages = $("pages")
  const b = await loadBook()
  if (!b) {
    pages.replaceChildren(el("p", "where", "This build was made without the book."))
    return
  }
  $("credits").textContent = `${b.title} · ${b.edition} · ${b.source}`
  if (page.kind === "toc") {
    const h = el("h2", "", words().contents)
    const list = el("ol", "toc")
    for (const c of b.chapters) {
      const li = el("li")
      li.append(el("span", "n", String(c.n)), el("span", "", c.title))
      li.onclick = () => { page = { kind: "chapter", n: c.n }; renderBook(); pages.scrollTop = 0 }
      list.append(li)
    }
    pages.replaceChildren(h, list)
  } else if (page.kind === "chapter") {
    const c = b.chapters.find((x) => x.n === page.n)
    const back = el("button", "back", "‹ " + words().contents)
    back.onclick = () => { page = { kind: "toc" }; renderBook() }
    const nav = el("div", "daynav")
    const prev = el("button", "nav", "‹"), next = el("button", "nav", "›")
    prev.disabled = c.n === 1
    next.disabled = c.n === b.chapters.length
    prev.onclick = () => { page = { kind: "chapter", n: c.n - 1 }; renderBook(); pages.scrollTop = 0 }
    next.onclick = () => { page = { kind: "chapter", n: c.n + 1 }; renderBook(); pages.scrollTop = 0 }
    nav.append(prev, el("span", "grow"), next)
    pages.replaceChildren(back, chapterHeading(c), ...c.quotes.map((q) => quoteBlock(q)), nav)
  } else {
    const needle = page.q.toLowerCase()
    const hits = []
    for (const c of b.chapters) for (const q of c.quotes)
      if (q.text.toLowerCase().includes(needle) || q.source.toLowerCase().includes(needle)) hits.push([c, q])
    pages.replaceChildren(...(hits.length
      ? hits.slice(0, 200).map(([c, q]) => quoteBlock(q, `${c.n}. ${c.title}`, needle))
      : [el("p", "where", words().no_matches)]))
  }
}

let searchTimer = null
$("search").addEventListener("input", (e) => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    const q = e.target.value.trim()
    page = q.length >= 2 ? { kind: "search", q } : { kind: "toc" }
    renderBook()
  }, 150)
})

// ---- views ------------------------------------------------------------------
async function show(next) {
  stopVoice()
  Lesson.stop()
  view = next
  $("today").hidden = view !== "today"
  $("card").hidden = $("book").hidden = view !== "book"
  $("tab-today").classList.remove("on")
  $("tab-book").classList.add("on")
  if (view === "book") {
    // Some browsers load the local voice list after the first request.
    window.speechSynthesis?.getVoices()
    await renderBook()
    $("search").focus()
  }
  else await renderToday({view:"daily"})
}

$("tab-today").onclick = () => show("today")
$("tab-book").onclick = () => show("book")
$("close").onclick = hide
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (view !== "today" || !Lesson.back()) hide()
    return
  }
  if (view !== "today" || Lesson.inCard() || e.target.matches("input,select")) return
  const rtl = document.documentElement.dir === "rtl"
  if (e.key === "ArrowLeft") step(rtl ? 1 : -1)
  if (e.key === "ArrowRight") step(rtl ? -1 : 1)
})
listen("day-changed", () => { offset = 0; renderToday() })
window.addEventListener("focus", applyTheme)
applyTheme()

async function consumeRequest() {
  const target = await invoke("take_request")
  if (target === "lesson") { offset=0; await show("today") }
  else if (target === "book") await show("book")
}
async function start() {
  await show("today")
  await listen("navigate",consumeRequest)
  await consumeRequest()
}
start()
