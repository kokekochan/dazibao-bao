// Both shells supply the selected quote, language and host actions. No date arithmetic here.
window.Lesson = (() => {
  const base = new URL('.', document.currentScript.src)
  const json = async name => {
    const response = await fetch(new URL(name + '.json', base))
    if (!response.ok) throw Error(name)
    return response.json()
  }
  const data = Promise.all(['lessons','characters','meanings','bao/wardrobe'].map(json))
  const timings = json('times').catch(() => ({}))
  const player = new Audio()
  // Bao changes her face only at these moments. Each pose is in bao/wardrobe.json.
  const POSES = {rest:'welcome', line:'read', chorus:'class', card:'teach', sound:'speak',
                 write:'write', missed:'retry', done:'complete'}
  // Torn paper for these elements, by selector. See torn.js for the options.
  const PAPER = [
    ['.heading h1', {depth:6, step:8, rim:0}],
    ['.red,.ink,.primary', {depth:4, step:7, rim:0}],
    ['.outline,.choice,.copy,.lang,.sayToggle,.restart', {depth:3, step:6, rim:2}],
    ['.mode[aria-current]', {depth:3, step:6, rim:0}],
    ['.tornPaper', {edges:'tb', depth:7, step:11, rim:3}]
  ]
  const paperSelector = PAPER.map(([selector])=>selector).join(',')
  const paper = new MutationObserver(changes => {
    if (!window.Torn) return
    // A render inserts a panel and its children in one batch. Scan each new
    // subtree once. The writer also inserts many SVG strokes during practice.
    const added = new Set()
    for (const change of changes) for (const node of change.addedNodes) {
      if (node instanceof HTMLElement && node.isConnected) added.add(node)
    }
    function apply(node) {
      if (node.classList.contains('torn')) return
      const match = PAPER.find(([selector])=>node.matches(selector))
      if (match) Torn.tear(node, match[1])
    }
    for (const node of added) {
      if (added.has(node.parentElement)) continue
      apply(node)
      node.querySelectorAll(paperSelector).forEach(apply)
    }
  })
  // A short sticker message. Only one at a time.
  let note
  function toast(text) {
    note?.remove()
    const n = note = document.createElement('div')
    n.className = 'toast'
    n.setAttribute('role','status')
    const star = document.createElement('b')
    star.textContent = '✓'
    star.setAttribute('aria-hidden','true')
    n.append(star, text)
    document.body.append(n)
    window.Torn?.tear(n, {depth:4, step:7, rim:0})
    setTimeout(() => n.classList.add('gone'), 1700)
    setTimeout(() => n.remove(), 2100)
  }
  const sayKey = 'dazibao.say.v1'
  let sayOn = true
  try { sayOn = localStorage.getItem(sayKey) !== 'off' } catch {}
  let firstLesson = true
  let generation = 0, active, reset, root, current, onBack, cueTimer
  let route = {view:'daily'}, leave, onKey

  // Hanzi Writer attaches pointer-end handlers to the document. Reuse its
  // drawing surface so that opening a card never adds another pair of handlers.
  const surface = document.createElement('div')
  let writer, strokeData, gridSize
  function resizeWriter(grid) {
    const size = grid.clientWidth
    if (!size || size === gridSize) return
    gridSize = size
    writer.updateDimensions({width:size, height:size, padding:size*.08})
  }
  const resize = window.ResizeObserver && new ResizeObserver(entries=>{
    for (const {target} of entries) if (target.contains(surface)) resizeWriter(target)
  })
  // Use spare space under the audio controls. Scale from the footer rule
  // without affecting the height of the page or the layout of the buttons.
  const fitBao = window.ResizeObserver && new ResizeObserver(entries=>{
    const end = entries[0].target.closest('.lessonEnd')
    if (!end?.isConnected) return
    const portrait = end.querySelector('.bao')
    const room = end.clientHeight - end.querySelector('.actions').offsetHeight - 4
    const limit = Math.min(end.clientWidth * .58, 244)
    if (!portrait.offsetWidth) return
    const scale = Math.min(room/portrait.offsetHeight,limit/portrait.offsetWidth)
    portrait.style.transform = scale > 1 ? 'scale('+scale+')' : ''
  })
  function closePractice() {
    resize?.disconnect()
    writer?.cancelQuiz()
    surface.remove()
  }
  async function prepareWriter(grid, character, strokes, reduced) {
    grid.append(surface)
    strokeData = strokes
    if (!writer) {
      gridSize = grid.clientWidth
      writer = new HanziWriter(surface,{
        width:gridSize, height:gridSize, padding:gridSize*.08, showCharacter:false,
        strokeColor:'#b51b22', outlineColor:'#dbceb8', highlightColor:'#244d68',
        drawingColor:'#171516', strokeAnimationSpeed:1.55, delayBetweenStrokes:100,
        charDataLoader:(_,load)=>load(strokeData), strokeFadeDuration:reduced ? 0 : 140
      })
    } else {
      resizeWriter(grid)
    }
    resize?.observe(grid)
    await writer.setCharacter(character)
    return writer
  }

  function stop() {
    generation++
    clearTimeout(cueTimer)
    player.pause()
    if (player.src) URL.revokeObjectURL(player.src)
    player.removeAttribute('src')
    if (reset) reset()
    reset = active = null
  }
  function clear() {
    fitBao?.disconnect()
    note?.remove()
    leave?.()
    leave = onKey = root.onscroll = null
    document.querySelector('.baoEarned')?.remove()
    Bao.close()
    stop()
    closePractice()
    onBack = null
    root.replaceChildren()
    root.scrollTop = 0
  }
  function el(parent, tag, cls, text) {
    const e = document.createElement(tag)
    e.className = cls
    if (text !== undefined) e.textContent = text
    parent.append(e)
    return e
  }
  // Print symbols share a 24-unit grid. Text stays available to screen readers
  // and as the native tooltip. Only controls get symbols, never lesson content.
  const art = {
    back:'<path d="M4 12h16M11 5l-7 7 7 7"/>',
    copy:'<rect x="8" y="8" width="12" height="13" rx="1"/><path d="M5 16H3V3h12v2"/>',
    copied:'<path d="M4 12l5 5L20 6"/>',
    outfits:'<path d="M9 6a3 3 0 1 1 4 3l-1 2L2 17v2h20v-2l-10-6"/>',
    info:'<circle cx="12" cy="12" r="9"/><path d="M11 11h1v5m-2 0h4"/><circle cx="12" cy="7.5" r="1.2" stroke="none" fill="currentColor"/>',
    line:'<path d="M6 3.5 21 12 6 20.5Z" fill="currentColor"/>',
    stop:'<rect x="5" y="5" width="14" height="14" rx="1" fill="currentColor"/>',
    listen:'<path d="M3 9h4l5-5v16l-5-5H3Z" fill="currentColor"/><path d="M16 8q4 4 0 8M19 5q6 7 0 14"/>',
    replay:'<path d="M4 10a8 8 0 1 1 1 7M4 4v6h6"/>',
    write:'<path d="M10 14 19 3q2-2 3 0l-9 13z" fill="#f3be75"/><path d="M11 14C4 12 7 19 2 20q10 2 11-4z" fill="currentColor"/><path d="m13 11 3 2M15 20h6"/>',
    chorus:'<path d="M9 16V5l11-2v11M9 9l11-2"/><ellipse cx="6" cy="17" rx="3" ry="2.5" fill="currentColor"/><ellipse cx="17" cy="15" rx="3" ry="2.5" fill="currentColor"/>',
    again:'<path d="M6 3h12v18l-6-4-6 4z"/>',
    skip:'<path d="M5 5l10 7-10 7zM19 5v14"/>',
    known:'<path d="M4 12l5 5L20 6"/>',
    next:'<path d="M4 12h16m-7-7 7 7-7 7"/>'
  }
  const stamps = {daily:'welcome',chapters:'read',characters:'write',
    outfits:'copy',line:'speak',chorus:'class',listen:'speak',write:'write',replay:'teach'}
  function mark(node, id, label) {
    node.dataset.symbol = id
    node.title = label
    node.setAttribute('aria-label',label)
    node.replaceChildren()
    const content = el(node,'span','emblem')
    content.setAttribute('aria-hidden','true')
    if (stamps[id]) Bao.stamp(content,stamps[id])
    if (art[id]) {
      const icon = document.createElementNS('http://www.w3.org/2000/svg','svg')
      icon.setAttribute('viewBox','0 0 24 24')
      icon.classList.add('symbol')
      icon.innerHTML = art[id]
      content.append(icon)
    }
    el(node,'span',node.classList.contains('mode')?'modeLabel':'spokenLabel',label)
    return node
  }
  const buttonArt = {back:'back',copy:'copy',outfits:'outfits',info:'info',
    line:'line',listen:'listen',replay:'replay',wide:'write',again:'again',skip:'skip',
    known:'known',prevPassage:'back',nextPassage:'next'}

  function button(parent, cls, text, action, label) {
    const b = el(parent,'button',cls,text)
    b.onclick = action
    if (label) { b.title = label; b.setAttribute('aria-label',label) }
    const id = buttonArt[cls.split(' ').pop()]
    if (id) mark(b,id,text.replace(/^[‹►↻写]\s+|\s+›$/g,''))
    return b
  }
  function render(host, next=route) {
    root = document.getElementById('today')
    current = host
    clear()
    route = host.hasCourse ? next : {view:'daily'}
    const here = route
    const go = target => render(host, target)
    const {quote:q,lang,date,offset,languages} = host
    const ui = window.DAZIBAO_UI[lang]
    let mascot
    document.documentElement.lang = lang
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr'
    paper.disconnect()
    paper.observe(root, {childList:true, subtree:true})
    const page = el(root,'div','sheet')
    const mast = el(page,'div','mast')
    mast.setAttribute('data-tauri-drag-region','')
    const brand = el(mast,'div','brand')
    brand.dir = 'ltr'
    el(brand,'span','seal','★')
    el(brand,'b','','大字报')
    el(brand,'span','latin','DAZIBAO')
    if (host.hasCourse) {
      page.classList.add('hasCourse')
      page.dataset.view = route.view
      const modes = el(mast,'nav','modes')
      modes.setAttribute('aria-label',ui.modes)
      const currentMode = Course.mode(route)
      for (const id of ['daily','chapters','characters']) {
        const item = button(modes,'mode',ui[id],()=>go({view:id}))
        mark(item,id,ui[id])
        item.dataset.mode = id
        if (id === currentMode) item.setAttribute('aria-current','page')
      }
    }
    if (host.hasBook !== false) {
      const book = button(mast,'plain bookBtn',ui.book,()=>{ stop(); host.book() },ui.openReader)
      if (host.hasCourse) book.classList.add('bookSearch')
    }
    if (host.close) button(mast,'plain x','×',host.close,ui.close)
    const panel = el(page,'div','panel lesson')
    const foot = el(page,'div','colophon')
    const choices = el(foot,'div','languages')
    choices.setAttribute('role','group')
    choices.setAttribute('aria-label','语言 / Language')
    for (const code of languages) {
      const option = button(choices,'lang',code,() => {
        if (lang !== code) host.language(code)
      }, code === 'zh' ? '中文' : 'English')
      option.lang = code
      option.setAttribute('aria-pressed',String(lang === code))
    }
    const tools = el(foot,'div','footTools')
    const outfits = button(tools,'plain outfits',ui.outfits,()=>mascot.open())
    outfits.setAttribute('aria-haspopup','dialog')
    outfits.hidden = true
    button(foot,'plain info',ui.credits,credits)
    const status = el(page,'div','message')
    status.setAttribute('role','status')
    async function play(id, btn, pose=POSES.sound, speed=1, tiles=[], cues=[]) {
      const same = active === btn
      stop()
      if (same) return
      status.textContent = ''
      const seq = generation, label = btn.title, symbol = btn.dataset.symbol
      const reader = mascot
      active = btn
      mark(btn,'stop',ui.stop)
      reset = () => {
        reader.speaking(null)
        mark(btn,symbol,label)
        tiles.forEach(tile => tile.classList.remove('lit'))
      }
      try {
        const blob = await host.audio(id)
        if (seq !== generation) return
        player.src = URL.createObjectURL(blob)
        player.preservesPitch = true
        player.webkitPreservesPitch = true
        player.playbackRate = speed
        player.onended = () => {
          if (seq !== generation) return
          if (tiles.length) {
            reader.finish(q.id)
          }
          stop()
        }
        await player.play()
        if (seq !== generation) return
        reader.speaking(pose,player,cues)
        // Use the media clock at each boundary. A delay on one tile must
        // not move the following ones, even at 0.7x speed.
        let lit = -1
        function follow() {
          if (seq !== generation) return
          const t = player.currentTime
          const i = cues.findIndex(([,end]) => t < end)
          const next = i >= 0 && t >= cues[i][0] ? i : -1
          if (lit !== next) {
            if (lit >= 0) tiles[lit].classList.remove('lit')
            if (next >= 0) tiles[next].classList.add('lit')
            lit = next
          }
          if (i < 0) return
          const boundary = cues[i][lit < 0 ? 0 : 1]
          cueTimer = setTimeout(follow, Math.max(5, (boundary - t) * 1000 / speed))
        }
        if (tiles.length) follow()
      } catch {
        if (generation === seq) { stop(); status.textContent = ui.unavailable }
      }
    }
    function subpage(title, cn, back) {
      panel.classList.remove('saying')
      fitBao?.disconnect()
      stop()
      panel.classList.remove('lesson')
      panel.replaceChildren()
      root.scrollTop = 0
      onBack = back
      const bar = el(panel,'div','subhead')
      button(bar,'plain back',ui.back,back).focus()
      el(bar,'strong','',lang==='zh' ? title : cn+'   /   '+title)
    }
    function credits() {
      leave?.()
      leave = onKey = root.onscroll = null
      closePractice()
      panel.className = 'panel'
      outfits.hidden = true
      subpage(ui.credits,'鸣谢',()=>go(here))
      const list = el(panel,'div','credits')
      el(list,'p','','Bao · '+(lang==='zh'?'根据提供的视频生成的插画':'AI illustrations based on the supplied video'))
      for (const [file, text] of [
        ['Privacy',lang==='zh' ? '隐私政策' : 'Privacy policy'],
        ['MIT','Hanzi Writer 3.7.3 · David Chanin'],
        ['Arphic','Hanzi Writer Data 2.0.1 · Make Me a Hanzi · Arphic Technology © 1999'],
        ['CC-BY-SA-4.0','English glosses adapted from CC-CEDICT · MDBG and contributors · CC BY-SA 4.0 · www.mdbg.net/chinese/dictionary?page=cc-cedict'],
        ['Unicode','Unicode 16.0 · Radical data © Unicode, Inc.'],
        ['Bao',lang==='zh' ? '宝的声音 · 苡柠 / 甜柠 · 仅限非商业使用' : 'Bao’s voice · Yining / Tianning · Non-commercial use only'],
        ['Apache-2.0','DiffSinger · OpenVPI · Apache 2.0']
      ]) {
        const row = el(list,'details','')
        el(row,'summary','',text)
        row.ontoggle = async () => {
          if (row.open && !row.querySelector('pre')) {
            el(row,'pre','',await (await fetch(new URL('licenses/'+file+'.txt',base))).text())
          }
        }
      }
    }
    // "Say it": simple English sound-alikes with tone shapes. See say.js.
    function syllable(parent, sound) {
      el(parent,'span','',sound.sound)
      parent.append(Say.shape(sound.tone))
      parent.classList.add('saySyl','tone'+sound.tone)
      return parent
    }
    // A gold "?" badge opens the plain-English guide for these syllables.
    function helpButton(parent, items) {
      const help = button(parent,'sayHelp','',()=>sayHelp(items),ui.howToSay)
      help.title = ui.howToSay
      el(help,'b','','?').setAttribute('aria-hidden','true')
      help.setAttribute('aria-haspopup','dialog')
      return help
    }
    // Each tile shows its pinyin or its sound-alike. The choice stays on this device.
    function sayLine(line, tiles, where) {
      if (!window.Say) return
      const labels = []
      line.forEach((t,i) => {
        const sound = Say.spell(t.py, t.spoken)
        if (!sound) return
        tiles[i].classList.add('hasSound')
        const label = syllable(el(tiles[i],'span','sound'), sound)
        label.setAttribute('aria-hidden','true')
        tiles[i].insertBefore(label, tiles[i].querySelector('b'))
        labels.push([tiles[i], t.ch+' '+t.py, Say.words(sound)])
      })
      const row = el(where,'div','say')
      row.lang = 'en'
      const toggle = button(row,'sayToggle','',()=>{
        sayOn = !sayOn
        sync()
        try { localStorage.setItem(sayKey, sayOn ? 'on' : 'off') } catch {}
      })
      el(toggle,'b','','ABC').setAttribute('aria-hidden','true')
      el(toggle,'span','',ui.sayIt)
      helpButton(row, line)
      function sync() {
        panel.classList.toggle('saying', sayOn)
        for (const [tile,py,guide] of labels) tile.setAttribute('aria-label', sayOn ? py+', '+ui.sayIt+' '+guide : py)
        toggle.setAttribute('aria-pressed', String(sayOn))
      }
      sync()
    }
    function sayCard(parent, pinyin, ch) {
      const sound = window.Say?.spell(pinyin)
      if (!sound) return
      const row = el(parent,'div','sayCard')
      row.lang = 'en'
      const syl = el(row,'span','')
      syl.setAttribute('role','img')
      syl.setAttribute('aria-label',Say.words(sound))
      syllable(syl,sound)
      helpButton(row, [{py:pinyin, ch}])
    }
    function sayHelp(items) {
      const dialog = el(panel,'dialog','sayBox')
      dialog.setAttribute('aria-labelledby','sayTitle')
      dialog.lang = 'en'
      el(dialog,'div','tornPaper').setAttribute('aria-hidden','true')
      const head = el(dialog,'div','sayHead')
      el(head,'h2','',ui.howToSay).id = 'sayTitle'
      const previous = onBack
      const close = () => {
        if (onBack === close) onBack = previous
        dialog.close()
        dialog.remove()
      }
      button(head,'plain x','×',close,ui.close)
      const body = el(dialog,'div','sayBody')
      const spelled = items.map(t => ({t, s:Say.spell(t.py, t.spoken)})).filter(x => x.s)
      el(body,'h3','',ui.sayTones)
      const tones = [...new Set(spelled.map(x => x.s.tone))].sort((a,b) => (a || 9) - (b || 9))
      for (const n of tones) {
        const row = el(body,'p','sayTone tone'+n)
        row.append(Say.shape(n))
        el(row,'b','',Say.tones[n].name)
        el(row,'span','',Say.tones[n].tip)
      }
      // One example for each tricky sound. A syllable can explain several sounds.
      const shown = new Set(), examples = []
      for (const x of spelled) {
        const fresh = x.s.tips.filter(id => !shown.has(id))
        fresh.forEach(id => shown.add(id))
        if (fresh.length) examples.push([x, fresh])
      }
      if (examples.length) el(body,'h3','',ui.saySounds)
      for (const [x, ids] of examples) {
        const row = el(body,'p','sayTip')
        const sample = el(row,'span','sayExample')
        if (x.t.ch) el(sample,'b','',x.t.ch).lang = 'zh-CN'
        sample.append(x.t.py+'  →  '+x.s.sound)
        for (const id of ids) el(row,'span','',Say.tips[id].tip)
      }
      const changed = spelled.filter(x => Number.isInteger(x.t.spoken) && x.t.spoken !== x.t.tone)
      if (changed.length) {
        el(body,'h3','',ui.sayChanged)
        const row = el(body,'p','sayTip')
        for (const x of changed) {
          const sample = el(row,'span','sayExample')
          el(sample,'b','',x.t.ch).lang = 'zh-CN'
          sample.append(x.t.py+'  →  ')
          syllable(el(sample,'span',''),x.s)
        }
        el(row,'span','',ui.sayChangedText)
      }
      el(body,'p','sayNote',ui.sayNote)
      onBack = close
      dialog.oncancel = e => { e.preventDefault(); close() }
      dialog.onclick = e => {
        if (e.target !== dialog) return
        const rect = dialog.getBoundingClientRect()
        if (e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom) close()
      }
      dialog.showModal()
    }
    async function card(t, i, info, gloss, wardrobe, options={}) {
      subpage(options.title || ui.character,'字卡',options.back || (async () => {
        await go({view:'daily'})
        root.querySelectorAll('.tile')[i]?.focus()
      }))
      options.header?.(panel.querySelector('.subhead'))
      outfits.hidden = false
      const box = el(panel,'div','study')
      const left = el(box,'div','practice')
      const grid = el(left,'div','grid')
      grid.setAttribute('aria-label',t.ch)
      const notes = el(box,'div','notes')
      const profile = el(notes,'div','profile')
      const details = el(profile,'div','definition')
      const tutor = Bao.mount(profile, wardrobe, {lang,ui,base}, POSES.card)
      mascot = tutor
      // The sound-alike sits beside the pinyin, so the card keeps its height.
      const readLine = el(details,'div','readLine')
      const py = el(readLine,'div','reading tone'+t.audio.slice(-1),t.solo)
      py.dir = 'ltr'
      if (lang !== 'zh') sayCard(readLine, t.solo, t.ch)
      options.readings?.(details)
      el(details,'div','meaning',gloss).lang = 'en'
      const facts = el(details,'div','facts')
      for (const [key,value] of [[ui.radical,info.radical],[ui.strokes,info.count]]) {
        const item = el(facts,'div','')
        el(item,'span','',key)
        el(item,'b','',value)
      }
      const controls = el(notes,'div','controls')
      const listen = button(controls,'ink listen',ui.listen,()=>play(t.audio,listen))
      const replay = button(controls,'outline replay',ui.replay,null)
      const write = button(controls,'red wide',ui.write,null)
      const score = el(notes,'div','score')
      score.setAttribute('role','status')
      options.extra?.(notes, panel)
      replay.disabled = write.disabled = true
      play(t.audio,listen)
      const strokes = await json('strokes/'+t.ch)
      if (!grid.isConnected) return
      const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
      const instance = await prepareWriter(grid,t.ch,strokes,reduced)
      if (!grid.isConnected) return
      let action = 0
      function animate() {
        tutor.show(POSES.card)
        const run = ++action
        instance.cancelQuiz()
        grid.onclick = animate
        grid.classList.remove('writing')
        score.textContent = ''
        if (!reduced) { instance.animateCharacter(); return }
        // Display complete stroke shapes in sequence, with no path motion.
        instance.hideCharacter({duration:0})
        grid.querySelector('.steps')?.remove()
        const ns = 'http://www.w3.org/2000/svg'
        const svg = document.createElementNS(ns,'svg')
        svg.setAttribute('viewBox','0 0 1024 1024')
        svg.classList.add('steps')
        grid.append(svg)
        strokes.strokes.forEach((d,n) => setTimeout(()=>{
          if (run!==action || !grid.isConnected) return
          const path = document.createElementNS(ns,'path')
          path.setAttribute('d',d)
          path.setAttribute('transform','translate(0 900) scale(1 -1)')
          svg.append(path)
        }, n*350))
      }
      function quiz() {
        tutor.show(POSES.write)
        action++
        grid.onclick = null
        grid.querySelector('.steps')?.remove()
        grid.classList.add('writing')
        instance.cancelQuiz()
        const update = (n,m) => { score.textContent = n+' / '+info.count+'   ·   '+ui.mistakes+' '+m }
        update(0,0)
        instance.quiz({
          showHintAfterMisses:1, highlightOnComplete:!reduced,
          // Bao looks puzzled after a miss and calm again after a good stroke.
          onMistake:s=>{ tutor.show(POSES.missed); update(s.strokeNum,s.totalMistakes); options.missed?.() },
          onCorrectStroke:s=>{ tutor.show(POSES.write); update(s.strokeNum+1,s.totalMistakes) },
          onComplete:s=>{
            if (!grid.isConnected) return
            tutor.show(POSES.done)
            toast(ui.complete+'  ·  '+t.ch)
            score.textContent = '✓ '+ui.complete+'   ·   '+ui.mistakes+' '+s.totalMistakes
            options.completed?.(s.totalMistakes)
          }
        })
      }
      replay.disabled = write.disabled = false
      replay.onclick = animate
      write.onclick = quiz
      animate()
    }
    if (route.view !== 'daily') {
      panel.className = 'panel course'
      onBack = () => go({view:'daily'})
      return data.then(async ([,chars,,wardrobe]) => {
        if (!page.isConnected || !panel.classList.contains('course')) return
        await Course.show({
          route:here, root, panel, host, lang, ui, chars, json, el, button, mark, go,
          card:(ch,reading,info,options)=>card(
            {ch,solo:reading.py,audio:reading.audio},0,info,reading.meaning,wardrobe,options),
          tutor(parent, pose) {
            const teacher = Bao.mount(parent,wardrobe,{lang,ui,base},pose)
            if (!mascot) mascot = teacher
            outfits.hidden = false
            return teacher
          },
          back:fn=>{onBack=fn}, key:fn=>{onKey=fn}, exit:fn=>{leave=fn},
          message:value=>{status.textContent=value}
        })
      }).catch(error=>{
        if (!page.isConnected || !panel.classList.contains('course')) return
        console.error(error)
        status.textContent = ui.noCourse
        button(panel,'outline',ui.tryAgain,()=>go(here))
      })
    }
    const bar = el(panel,'div','headline')
    const title = el(bar,'div','heading')
    el(title,'h1','','今日一课').lang = 'zh-CN'
    if (lang!=='zh') el(title,'strong','',ui.lesson)
    // The date and the Say it switch share the right side, so the lesson needs no extra row.
    const side = el(bar,'div','side')
    const nav = el(side,'div','dates')
    button(nav,'arrow','‹',()=>host.step(-1),ui.previous)
    el(nav,'time','',date.replaceAll('-','.')).dir = 'ltr'
    button(nav,'arrow','›',()=>host.step(1),ui.next).disabled = offset>=0
    return data.then(async ([lessons,chars,meanings,wardrobe]) => {
      if (!page.isConnected || !bar.isConnected) return
      const line = lessons[q.id]
      if (line.length > 6) panel.classList.add('extended')
      if (line.length > 10) panel.classList.add('long')
      if (line.length > 17) panel.classList.add('dense')
      const row = el(panel,'div','tiles')
      row.dir='ltr'
      // Wrap at punctuation first. Only split a clause if it cannot fit on one row.
      let clause, word
      const tiles = line.map((t,i) => {
        const newClause = !i || line[i-1].mark
        if (newClause) clause = el(row,'div','clause')
        if (newClause || line[i-1].word !== t.word) word = el(clause,'div','word')
        const tile = button(word,'tile','',()=>card(t,i,chars[t.ch],meanings[t.audio],wardrobe),t.ch+' '+t.py)
        el(tile,'span','py tone'+t.tone,t.py)
        if (t.spoken !== t.tone) tile.classList.add('changed')
        el(tile,'b','',t.ch).lang = 'zh-CN'
        if (t.mark) el(word,'span','punct',t.mark)
        return tile
      })
      if (lang === 'zh' || !window.Say) el(panel,'div','hint',ui.hint)
      else sayLine(line, tiles, side)
      const translation = el(panel,'div','translation')
      if (lang !== 'zh') el(translation,'p','',q.tr[lang] || q.tr.en)
      el(translation,'small','',lang==='zh' ? q.source.zh+' '+q.source.year : q.source.en+'  ·  '+q.source.year)
      button(translation,'plain copy',ui.copy,async e=>{
        const b=e.currentTarget
        try { await host.copy() } catch { status.textContent = ui.copyError; return }
        if (b.isConnected) toast(ui.copied)
      })
      const end = el(panel,'div','lessonEnd')
      const actions = el(end,'div','actions')
      mascot = Bao.mount(end, wardrobe, {lang,ui,base}, POSES.rest, {sun:true})
      outfits.hidden = false
      if (firstLesson) mascot.portrait.classList.add('arrive')
      firstLesson = false
      const controls = el(actions,'div','controls')
      const lineBtn = button(controls,'red line',ui.line,async ()=>{
        const cues = (await timings)[q.id]?.cues
        if (!cues || cues.length!==tiles.length) { status.textContent=ui.unavailable; return }
        const pose = chorus.checked ? POSES.chorus : POSES.line
        if (lineBtn.isConnected) play((chorus.checked?'g':'')+q.id,lineBtn,pose,slow.checked ? .7 : 1,tiles,cues)
      })
      function option(text) {
        const label = el(controls,'label','choice')
        const input = el(label,'input','')
        input.type='checkbox'
        input.onchange=stop
        input.setAttribute('aria-label',text)
        if (text===ui.chorus) mark(el(label,'span',''),'chorus',text)
        else el(label,'span','','0.7×')
        label.title = text
        return input
      }
      const slow = option('0.7×'), chorus = option(ui.chorus)
      slow.setAttribute('aria-label',ui.slow+' 0.7×')
      slow.parentNode.title = ui.slow+' 0.7×'
      const changes = line.filter(t=>t.spoken!==t.tone)
      if (changes.length) el(actions,'p','sandhi',ui.spoken+'   ·   '+changes.map(t=>t.ch+' '+t.tone+' → '+(t.spoken||ui.neutral)).join('   /   '))
      fitBao?.observe(end)
      fitBao?.observe(actions)
    })
  }
  document.addEventListener('keydown',e=>{
    if (!root || root.hidden || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey ||
        e.target.closest?.('input,textarea,select,dialog')) return
    if (e.key === 'Escape' && onBack) {
      e.preventDefault()
      e.stopImmediatePropagation()
      onBack()
    } else if (onKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
      e.preventDefault()
      e.stopImmediatePropagation()
      onKey(e.key === 'ArrowLeft' ? -1 : 1)
    }
  })
  return {render,stop,back:()=>{ if (Bao.close()) return true; if (!onBack) return false; onBack(); return true },
          inCard:()=>!!onBack, refresh:()=>render(current)}
})()
