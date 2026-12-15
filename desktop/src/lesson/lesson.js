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
    leave?.()
    leave = onKey = root.onscroll = null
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
  function button(parent, cls, text, action, label) {
    const b = el(parent,'button',cls,text)
    b.onclick = action
    if (label) { b.title = label; b.setAttribute('aria-label',label) }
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
    const outfits = button(foot,'plain outfits',ui.outfits,()=>mascot.open())
    outfits.setAttribute('aria-haspopup','dialog')
    outfits.hidden = true
    button(foot,'plain',ui.credits,credits)
    const status = el(page,'div','message')
    status.setAttribute('role','status')
    async function play(id, btn, pose='speak', speed=1, tiles=[], cues=[]) {
      const same = active === btn
      stop()
      if (same) return
      status.textContent = ''
      const seq = generation, label = btn.textContent
      const reader = mascot
      active = btn
      btn.textContent = '■  ' + ui.stop
      reset = () => {
        reader.speaking(null)
        btn.textContent = label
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
          if (tiles.length) reader.show('smile')
          stop()
        }
        await player.play()
        if (seq !== generation) return
        reader.speaking(pose)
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
      fitBao?.disconnect()
      stop()
      panel.classList.remove('lesson')
      panel.replaceChildren()
      root.scrollTop = 0
      onBack = back
      const bar = el(panel,'div','subhead')
      button(bar,'plain back','‹  '+ui.back,back).focus()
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
      const tutor = Bao.mount(profile, wardrobe, {lang,ui,base}, 'teach')
      mascot = tutor
      const py = el(details,'div','reading tone'+t.audio.slice(-1),t.solo)
      py.dir = 'ltr'
      options.readings?.(details)
      el(details,'div','meaning',gloss).lang = 'en'
      const facts = el(details,'div','facts')
      for (const [key,value] of [[ui.radical,info.radical],[ui.strokes,info.count]]) {
        const item = el(facts,'div','')
        el(item,'span','',key)
        el(item,'b','',value)
      }
      const controls = el(notes,'div','controls')
      const listen = button(controls,'ink','►  '+ui.listen,()=>play(t.audio,listen))
      const replay = button(controls,'outline','↻  '+ui.replay,null)
      const write = button(controls,'red wide','写   '+ui.write,null)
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
        tutor.show('teach')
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
        tutor.show('write')
        action++
        grid.onclick = null
        grid.querySelector('.steps')?.remove()
        grid.classList.add('writing')
        instance.cancelQuiz()
        const update = (n,m) => { score.textContent = n+' / '+info.count+'   ·   '+ui.mistakes+' '+m }
        update(0,0)
        instance.quiz({
          showHintAfterMisses:1, highlightOnComplete:!reduced,
          onMistake:s=>{ tutor.show('retry'); update(s.strokeNum,s.totalMistakes); options.missed?.() },
          onCorrectStroke:s=>{ tutor.show('correct'); update(s.strokeNum+1,s.totalMistakes) },
          onComplete:s=>{
            if (!grid.isConnected) return
            tutor.show('complete')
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
          route:here, root, panel, host, lang, ui, chars, json, el, button, go,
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
    const nav = el(bar,'div','dates')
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
        el(tile,'span','tone'+t.tone,t.py)
        el(tile,'b','',t.ch).lang = 'zh-CN'
        if (t.mark) el(word,'span','punct',t.mark)
        return tile
      })
      el(panel,'div','hint',ui.hint)
      const translation = el(panel,'div','translation')
      if (lang !== 'zh') el(translation,'p','',q.tr[lang] || q.tr.en)
      el(translation,'small','',lang==='zh' ? q.source.zh+' '+q.source.year : q.source.en+'  ·  '+q.source.year)
      button(translation,'plain copy',ui.copy,async e=>{
        const b=e.currentTarget
        await host.copy()
        if (!b.isConnected) return
        b.textContent = ui.copied
        mascot.show('copy')
      })
      const end = el(panel,'div','lessonEnd')
      const actions = el(end,'div','actions')
      mascot = Bao.mount(end, wardrobe, {lang,ui,base})
      outfits.hidden = false
      if (firstLesson) mascot.portrait.classList.add('arrive')
      firstLesson = false
      const controls = el(actions,'div','controls')
      const lineBtn = button(controls,'red line','►   '+ui.line,async ()=>{
        const cues = (await timings)[q.id]?.cues
        if (!cues || cues.length!==tiles.length) { status.textContent=ui.unavailable; return }
        const pose = chorus.checked ? 'class' : slow.checked ? 'slow' : 'read'
        if (lineBtn.isConnected) play((chorus.checked?'g':'')+q.id,lineBtn,pose,slow.checked ? .7 : 1,tiles,cues)
      })
      function option(text) {
        const label = el(controls,'label','choice')
        const input = el(label,'input','')
        input.type='checkbox'
        input.onchange=stop
        el(label,'span','',text)
        return input
      }
      const slow = option(ui.slow+' 0.7×'), chorus = option(ui.chorus)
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
