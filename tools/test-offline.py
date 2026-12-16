"""Check both private exports without a server or a network connection."""
import argparse
import json
from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright


root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("folder", nargs="?", type=Path, default=root / ".cache/private-pages")
parser.add_argument("--all-audio", action="store_true", help="Let both Play all tests run to the end")
args = parser.parse_args()
vectors = json.loads((root / "quotes/vectors.json").read_bytes())


def open_page(browser, filename, aac, errors):
    page = browser.new_page(viewport={"width": 760, "height": 660}, locale="en-US", reduced_motion="reduce")
    url = "https://lesson.invalid/" + filename
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text[:200]) if m.type == "error" else None)
    page.context.set_offline(True)

    def serve(route):
        if route.request.url == url:
            route.fulfill(body=(args.folder / filename).read_text(encoding='utf-8'),
                          content_type='text/html; charset=utf-8')
        else:
            errors.append(route.request.url[:100])
            route.abort()

    page.route("**/*", serve)
    if aac:
        # Force the format used on devices that do not support Opus.
        page.add_init_script("""{
          const canPlay = HTMLMediaElement.prototype.canPlayType
          HTMLMediaElement.prototype.canPlayType = function(type) {
            return type.includes('opus') ? '' : canPlay.call(this,type)
          }
        }""")
    page.goto(url, timeout=150000)
    return page


def check_paper(page, selector):
    # A dark OS preference and forced page darkening are separate settings.
    # Check the pixels. Computed CSS values can stay the same after recolouring.
    page.set_viewport_size({"width": 360, "height": 613})
    page.locator(selector).first.wait_for()
    page.evaluate("document.fonts.ready")
    session = page.context.new_cdp_session(page)
    try:
        page.emulate_media(color_scheme="light")
        original = page.screenshot()
        page.emulate_media(color_scheme="dark")
        assert page.screenshot() == original, "The OS theme changed the paper"
        session.send("Emulation.setAutoDarkModeOverride", {"enabled": True})
        assert page.screenshot() == original, "The browser darkened the paper"
    finally:
        session.send("Emulation.setAutoDarkModeOverride", {"enabled": False})
        session.detach()
        page.emulate_media(color_scheme="light")
        page.set_viewport_size({"width": 760, "height": 660})


def test_list(page, aac):
    check_paper(page, ".ch")
    assert page.locator("article").count() == 25
    assert page.locator(".ch:enabled").count() == 296
    assert page.evaluate("""Object.keys(clips).length===224 && quotes.every(q =>
      q.tiles.map(t => t.ch+(t.mark||'')).join('') === q.zh)""")
    for width in [1080, 675, 420, 360, 320]:
        page.set_viewport_size({"width": width, "height": 740})
        assert page.evaluate("""document.documentElement.scrollWidth <= innerWidth &&
          [...document.querySelectorAll('.terms,article,.row')].every(e=>e.scrollWidth-e.clientWidth<=3)"""), width

    page.locator(".ch").first.click()
    page.locator(".ch.on").first.wait_for()
    page.locator("body:not(.playing)").wait_for()
    page.locator("#class").set_checked(aac)
    page.locator("#slow").set_checked(aac)
    page.evaluate("""() => {
      window.starts = []
      window.ends = 0
      window.lit = []
      media.addEventListener('play', () => starts.push([current.i, media.playbackRate, media.preservesPitch]))
      media.addEventListener('ended', () => ++window.ends)
      const tiles = Array.from(document.querySelectorAll('.ch'))
      new MutationObserver(records => {
        for (const {target} of records) {
          if (target.matches('.ch.on')) lit.push(tiles.indexOf(target))
        }
      }).observe(document.querySelector('main'), {attributes:true,attributeFilter:['class'],subtree:true})
    }""")
    page.locator("#run").click()
    page.locator("#status", has_text="Lesson 2 of 25").wait_for(timeout=20000)
    assert ("Class" if aac else "Bao") in page.locator("#status").inner_text()
    if args.all_audio:
        page.locator("body:not(.playing)").wait_for(timeout=250000)
        assert page.evaluate("starts") == [[i, .7 if aac else 1, True] for i in range(25)]
        assert page.evaluate("window.ends") == 25
        lit = page.evaluate("lit")
        assert lit == list(range(296)), (
            "AAC Class" if aac else "Opus solo", len(lit), "highlights",
            "missing", sorted(set(range(296))-set(lit)), "out of order or repeated",
            [(a,b) for a,b in zip(lit,lit[1:]) if b <= a])
    else:
        page.keyboard.press("Escape")
    assert page.evaluate("!current && media.paused && !document.querySelector('.ch.on, .selected')")
    page.locator("summary").click()
    assert "Yining" in page.locator("pre").inner_text()


def test_full(page, aac):
    check_paper(page, ".tile")
    assert page.evaluate("preferred[0]") == ("m4a" if aac else "opus")
    assert page.evaluate("""v=>v.cases.every(c=>{
      const day=dayNumber(new Date(c.date+'T12:00:00'))
      return day===c.day && indexForDay(day,v.count)===c.index
    })""", vectors)
    assert page.evaluate("""() => {
      const {cards,chapters}=pack.files['course.json']
      const expected = new Set(Object.values(pack.files['lessons.json']).flat().map(t=>t.audio))
      for (const q of pack.quotes.quotes) { expected.add(q.id); expected.add('g'+q.id) }
      for (const r of Object.values(cards).flat()) expected.add(r.audio)
      return Object.keys(pack.audio).length === expected.size &&
        [...expected].every(id=>pack.audio[id]?.opus && pack.audio[id].m4a) &&
        Object.keys(cards).length === 1604 && chapters.length === 33 &&
        pack.book.chapters.flatMap(c=>c.quotes).length === 427
    }""")
    if args.all_audio:
        # Decode real compressed media from the exported document. Limit the
        # number of concurrent decodes to keep memory low on small machines.
        count = page.evaluate("""async ext => {
          const audio = new AudioContext()
          const clips = Object.keys(pack.audio)
          try {
            for(let i=0;i<clips.length;i+=4) {
              await Promise.all(clips.slice(i,i+4).map(async id=>{
                const buffer = await audio.decodeAudioData(bytesFor(id,ext).buffer)
                if (buffer.duration<.15 || !buffer.getChannelData(0).some(x=>Math.abs(x)>.01))
                  throw Error('Empty sound '+id+'.'+ext)
              }))
            }
          } finally { await audio.close() }
          return clips.length
        }""", "m4a" if aac else "opus")
        print(count, "AAC" if aac else "Opus", "recordings decoded in Chromium", flush=True)
    page.locator(".line").click()
    page.locator(".tile.lit").first.wait_for()
    page.locator(".line", has_text="Play").wait_for()
    page.locator(".tile").first.click()
    page.locator(".steps path").first.wait_for()
    page.locator(".ink", has_text="Listen").wait_for()
    assert not page.locator(".message").inner_text()
    page.locator(".wide").click()
    page.locator(".writing").wait_for()
    page.locator(".back").click()
    page.emulate_media(color_scheme="dark")
    page.locator(".bookBtn").click()
    assert page.locator(".toc li").count() == 33
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "dark"
    page.locator("#search").fill("people")
    page.locator("mark").first.wait_for()
    # Test the speech API contract separately from the real AAC and Opus checks.
    # The first voice requires a network. It must never receive the passage.
    page.evaluate("""() => {
      window.calls=[]
      Object.defineProperty(window,'speechSynthesis',{configurable:true,value:{
        getVoices:()=>[{lang:'en-US',localService:false},{lang:'en-GB',localService:true}],
        speak:line=>calls.push([line.text,line.lang,line.voice.localService]),
        cancel:()=>calls.push('stop')
      }})
      window.SpeechSynthesisUtterance=class {constructor(text){ this.text=text }}
    }""")
    read = page.locator(".quote .play").first
    expected = page.locator(".quote p").first.text_content()
    read.click()
    assert page.evaluate("calls") == [[expected, 'en-GB', True]]
    read.click()
    assert page.evaluate("calls.at(-1)") == "stop"
    # Check every word boundary and replay the longest passage with a test
    # synthesizer. A late completion after Stop cannot start another utterance.
    assert page.evaluate("""async () => {
      const quotes=pack.book.chapters.flatMap(c=>c.quotes)
      const q=quotes.find(q=>q.id==='c29q01')
      if (!quotes.every(item=>{
        const parts=spokenParts(item.text)
        return parts.join(" ")===item.text && parts.every(p=>p.length>0 && p.length<=240)
      })) return false
      const button=playButton(q)
      const heard=[]
      let pending
      speechSynthesis.speak=line=>{ heard.push(line.text); pending=line }
      button.click()
      pending.onend()
      button.click()
      await new Promise(r=>setTimeout(r,25))
      if (heard.length!==1 || narration) return false
      heard.length=0
      button.click()
      for (let i=0; narration && i<100; i++) {
        pending.onend()
        await new Promise(r=>setTimeout(r,5))
      }
      return !narration && heard.length>1 && heard.join(" ")===q.text
    }""")
    page.evaluate("calls.length=0")
    page.evaluate("speechSynthesis.getVoices=()=>[{lang:'en-US',localService:false}]")
    read.click()
    assert 'offline English voice' in read.inner_text()
    assert not page.evaluate("calls")
    # WebKitGTK reports its built-in Flite backend as non-local. An HTML file
    # and any voice with an external URI must never use this desktop exception.
    assert page.evaluate("""() => {
      const voices=['kal','slt','rms','awb'].map(name=>({
        name,lang:'en-US',voiceURI:'',localService:false
      }))
      const browser=englishVoice(voices)
      const before=shown
      try {
        shown={...shown,linuxWebKit:true}
        const selected=englishVoice(voices)
        const subset=englishVoice(voices.slice(0,3))
        voices[1].voiceURI='https://invalid.example/'
        return !browser && selected?.name==='slt' && !subset && !englishVoice(voices)
      } finally { shown=before }
    }""")
    page.locator("#tab-today").click()
    page.locator("[data-mode=chapters]").click()
    page.locator(".readOn").click()
    assert page.locator(".panel").get_attribute("data-passage") == "c01q01"
    page.locator(".glyph").first.click()
    page.locator(".steps path").first.wait_for()
    page.locator(".ink", has_text="Listen").wait_for()
    assert not page.locator(".message").inner_text()
    page.keyboard.press("Escape")
    page.locator("[data-mode=characters]").click()
    page.locator(".startPractice").click()
    page.locator(".wide:enabled").wait_for()
    page.locator(".known").click()
    page.locator(".folio", has_text="1 / 1,604").wait_for()
    page.locator("[data-mode=daily]").click()
    page.locator(".lang", has_text="zh").click()
    page.locator('html[lang="zh"]').wait_for()


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
    for aac in [False, True]:
        for filename, test in [("Bao-readings.html", test_list), ("Dazibao-Bao.html", test_full)]:
            errors = []
            page = open_page(browser, filename, aac, errors)
            test(page, aac)
            page.close()
            assert not errors, errors[:4]
            print(filename, "AAC" if aac else "Opus", "passed offline", flush=True)
    browser.close()
