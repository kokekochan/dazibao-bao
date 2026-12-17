// The lesson and the offline listening page share the same 4 × 3 pose sheets.
window.Bao = (() => {
  const key = 'dazibao.bao.outfit'
  const wearers = new WeakMap()
  let choice, dialog
  // Some browsers block storage for a standalone HTML file. The outfit
  // still lasts for this session, including changes of language or date.
  try { choice = localStorage.getItem(key) } catch {}

  function close() {
    if (!dialog) return false
    dialog.close()
    dialog.remove()
    dialog = null
    return true
  }
  function button(parent, cls, label, action) {
    const b = document.createElement('button')
    b.type = 'button'
    b.className = cls
    b.setAttribute('aria-label', label)
    b.onclick = action
    parent.append(b)
    return b
  }
  // Coordinates use the original 512 px frame. The reading pose uses one master for every outfit.
  const mouths = {read:[225,318], slow:[295,314], class:[226,311], speak:[219,322]}
  const lips = [
    '<path d="M-17 -2 Q-10 8 -1 -2 Q8 8 17 -2" fill="none"/>',
    '<ellipse rx="10" ry="12" fill="#ec8b87"/>',
    '<path fill="#642031" d="M-19 -12 Q-9 -8 0 -13 Q9 -8 19 -12 C17 25 -15 25 -19 -12Z"/><path fill="#fa5752" stroke="none" d="M-12 1 Q-3 -7 14 -3 C10 18 -6 20 -12 1"/>'
  ]
  function svg(parent, cls, art, size=512) {
    const layer = document.createElementNS('http://www.w3.org/2000/svg','svg')
    layer.setAttribute('viewBox','0 0 '+size+' '+size)
    layer.setAttribute('class', cls)
    layer.setAttribute('aria-hidden','true')
    layer.innerHTML = art // Only fixed drawing paths and numeric coordinates.
    parent.append(layer)
    return layer
  }

  // Read the media clock again at each change. Slow playback, gaps between
  // phrases and an interrupted line must never leave a looping animation.
  function animate(node, pose, media, cues) {
    if (!media || !mouths[pose] || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    // Keep an earned clip on the same layer as the original entry animation.
    node.classList.remove('arrive')
    const [x,y] = mouths[pose]
    const patch = pose==='class' ? '<rect x="-22" y="-22" width="44" height="46" rx="6"' :
      pose==='read' ? '<rect x="-22" y="-13" width="44" height="21" rx="6"' : '<ellipse rx="21" ry="16"'
    const mouth = svg(node,'baoVoice',
      '<g transform="translate('+x+' '+y+')" stroke="#110e0b" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round">'+
      patch+' fill="#fbf2e7" stroke="none"/>'+
      lips.map(path=>'<g>'+path+'</g>').join('')+'</g>'+
      (pose==='class' ? '<g class="wave"><path d="M398 345 L393 300 Q397 281 411 290 Q417 293 417 314 L419 343" fill="#302723" stroke="#110e0b" stroke-width="7" stroke-linecap="round"/></g>' : ''))
    const frames = [...mouth.firstElementChild.children].slice(1)
    let timer
    function tick() {
      const t = media.currentTime
      const line = cues.length ? cues : [[0, media.duration]]
      const i = line.findIndex(([,end])=>t < end)
      const [start,end] = line[i] || [Infinity,Infinity]
      const fraction = (t-start)/(end-start)
      const open = i>=0 && t>=start && !media.paused
      const frame = !open || fraction>=.9 ? 0 : fraction<.18 || fraction>=.65 ? 1 : 2
      const shape = ['closed','round','open'][frame]
      if (node.dataset.mouth!==shape) node.dataset.mouth = shape
      frames.forEach((g,n)=>g.style.display = n===frame ? '' : 'none')
      if (pose==='class') {
        // One small wave on the first beat. The original baton stays still.
        const finger = mouth.lastElementChild
        finger.style.display = i===0 && open && fraction<.9 ? '' : 'none'
        const angle = frame===2 ? 14 : -10
        finger.setAttribute('transform','rotate('+angle+' 405 344)')
      }
      if (i<0 || media.paused) return
      const next = [.18,.65,.9,1].find(n=>fraction<n) ?? 1
      const boundary = t<start ? start : start+next*(end-start)
      timer = setTimeout(tick, Math.max(8,1000*(boundary-t)/media.playbackRate))
    }
    function sync() { clearTimeout(timer); tick() }
    const changes = ['playing','pause','seeked','ratechange','durationchange']
    changes.forEach(name=>media.addEventListener(name,sync))
    tick()
    return () => {
      clearTimeout(timer)
      changes.forEach(name=>media.removeEventListener(name,sync))
      mouth.remove()
      delete node.dataset.mouth
    }
  }

  // Each pin uses the same drawing on the fringe, the picker and the unlock badge.
  const star = 'M0 -47L13 -15L47 -13L20 9L29 43L0 24L-29 43L-20 9L-47 -13L-13 -15Z'
  const clips = [
    ['none',0,'None','不佩戴','<circle r="30" fill="none"/><path d="M-21 21 L21 -21"/>'],
    ['star',1,'Red star','红星',
      '<path d="'+star+'" fill="#ffce55"/><path d="'+star+'" transform="scale(.71)" fill="#df231e" stroke="none"/>'],
    ['sponge',5,'Mao-Spontex','海绵',
      '<g transform="rotate(-12)"><rect x="-44" y="-13" width="88" height="46" rx="10" fill="#309670"/>'+
      '<path fill="#ffdb4f" d="M-44 -13Q-44 -26 -31 -26H31Q44 -26 44 -13V8Q44 19 33 19H-33Q-44 19 -44 8Z"/>'+
      '<g fill="#df8617" stroke="none"><circle cx="-27" cy="-8" r="7"/><circle cx="-7" cy="5" r="5"/>'+
      '<circle cx="8" cy="-12" r="4"/><circle cx="25" cy="2" r="7"/></g></g>'+
      '<g fill="#e1fbff" stroke-width="5"><circle cx="-24" cy="-31" r="11"/><circle cx="-3" cy="-41" r="6"/></g>'],
    ['flag',10,'Red flag','红旗',
      '<path fill="#e72a23" d="M-32 -32C-7 -54 8 -14 42 -35L35 11C7 33 -4 -6 -32 14Z"/>'+
      '<path d="M-32 -36V43" stroke-width="12"/><path d="M-32 -36V43" stroke="#ffce55" stroke-width="4"/>'+
      '<circle cx="-32" cy="-37" r="7" fill="#ffce55"/>'],
    ['megaphone',15,'May ’68 megaphone','五月风暴扩音器',
      '<path fill="#da2921" d="M-30 15L-15 44L0 39L-10 12Z"/>'+
      '<path fill="#fff1cd" d="M-22 -8Q-4 -14 17 -41L36 18Q6 10 -16 17Z"/>'+
      '<path fill="#ef3726" d="M-43 0L-21 -8L-13 18L-35 25Q-41 27 -44 17L-47 8Q-48 2 -43 0Z"/>'+
      '<rect x="17" y="-45" width="14" height="69" rx="7" fill="#ef3726" transform="rotate(-18 24 -11)"/>'+
      '<path d="M34 -30L41 -39M40 -14L48 -16" stroke="#e2291e" stroke-width="7"/>'],
    ['mango',25,'Golden mango','金芒果',
      '<path fill="#ffbc20" d="M-9 -24C15 -41 40 -21 38 6C36 33 4 52 -28 40Q-46 33 -36 21C-20 5 -30 -9 -9 -24Z"/>'+
      '<path fill="#ffdf53" stroke="none" d="M-10 -18C3 -29 25 -25 28 -6C32 19 1 40 -32 31C-22 21 -24 -5 -10 -18Z"/>'+
      '<path d="M-11 0Q-8 -11 2 -13" stroke="#fff9cd" stroke-width="8"/>'+
      '<path fill="#61a442" d="M-2 -26Q-11 -52 -45 -37Q-26 -7 -2 -26Z"/><path d="M-1 -24Q-2 -38 8 -44"/>']
  ]
  // Earlier versions stored different IDs for the same lesson milestones.
  const previousClip = {
    blossom:'star', bamboo:'sponge', pave:'sponge', bow:'flag',
    moon:'megaphone', 'hammer-sickle':'megaphone', crown:'mango', 'red-book':'mango'
  }
  const clipKey = 'dazibao.bao.clip', lessonsKey = 'dazibao.bao.lines'
  let clip = clips[0]
  const studied = new Set()
  const valid = id=>typeof id==='string' && /^q(0[1-9]|1\d|2[0-5])$/.test(id)
  try {
    const ids = JSON.parse(localStorage.getItem(lessonsKey))
    if (Array.isArray(ids)) ids.filter(valid).forEach(id=>studied.add(id))
    const saved = localStorage.getItem(clipKey)
    clip = clips.find(([id,n])=>id===(previousClip[saved] || saved) && n<=studied.size) || clip
  } catch {}
  // Low oval lenses sit just below the pupils. Bao can look over the rims.
  const bridges = {
    welcome:[295,279,-7], read:[224,303,3], slow:[292,289,-7], class:[224,257,6],
    copy:[295,279,-7], speak:[220,288,7], teach:[302,277,-6], write:[236,304,2],
    retry:[283,277,-17], correct:[222,266,7], complete:[296,258,-5], smile:[222,266,6]
  }
  const lens = '<path fill="#141316" fill-opacity=".92" stroke="#0a0909" stroke-width="8" d="M18 -3 C19 -24 104 -29 109 -16 C116 8 85 25 54 24 Q21 23 18 -3Z"/>'+
    '<path d="M32 -8 Q54 -15 76 -14 Q46 -10 32 -4Z" fill="#535052"/>'+
    '<circle cx="101" cy="-11" r="3" fill="#c6b99f"/>'
  const shades = '<path d="M-126 -41 L-104 -11 M-20 -6 Q0 -16 20 -6 M104 -11 L126 -41" stroke="#0d0b0b" stroke-width="9" stroke-linecap="round" fill="none"/>'+
    lens+'<g transform="scale(-1 1)">'+lens+'</g>'
  const beret = '<g stroke="#0e0c0b" stroke-width="8" stroke-linejoin="round">'+
    '<path d="M215 44 Q203 26 208 17 L220 13 Q218 25 230 37" fill="#242123"/>'+
    '<path d="M128 112 Q124 92 146 66 C151 47 183 31 208 31 Q230 24 253 39 Q269 47 306 52 C326 55 335 67 348 70 Q376 74 391 108 Q409 149 375 171 L348 153 Q277 104 211 102 Q158 101 128 112Z" fill="#211f21"/>'+
    '<path d="M132 100 C193 70 308 97 366 149 L355 158 Q252 83 129 116Z" fill="#141315" stroke-width="6"/>'+
    '<path d="M154 73 Q164 48 201 43 Q181 49 168 71 L170 61Z M311 64 Q352 80 350 105 L342 89Z M368 93 Q390 108 383 140 Q381 112 368 93" fill="#3c393a" stroke="none"/></g>'
  const extras = [
    ['beret','Black beret','黑色贝雷帽',beret,'translate(-39 0) scale(.56)'],
    ['shades','Sunglasses','黑色墨镜',shades,'translate(110 59) scale(.82)']
  ]
  const extraKey = 'dazibao.bao.accessories'
  const worn = new Set()
  try {
    const saved = JSON.parse(localStorage.getItem(extraKey))
    if (Array.isArray(saved)) for (const [id] of extras) if (saved.includes(id)) worn.add(id)
  } catch {}
  // Trace only clothing. Leave the master book, hands and head untouched.
  const uniform = '<g stroke="#110e0b" stroke-width="8" stroke-linejoin="round" fill="#11502b">'+
    '<path d="M173 350 Q118 361 98 426 L122 452 Q125 426 145 424 L137 387 L155 378 Q195 378 231 403 Q269 379 310 379 L329 389 L321 424 Q343 428 347 456 L379 426 Q359 367 303 349 Q238 341 173 350Z"/>'+
    '<path d="M126 481 Q152 493 175 474 L231 494 L289 474 Q315 490 340 482 L346 496 H125Z"/>'+
    '<path fill="#ed2524" d="M176 347 L200 341 L237 353 L224 378 L187 366Z M254 353 L286 343 L308 350 L294 366 L265 377Z M328 401 L363 389 L378 422 L344 432 L325 423Z"/>'+
    '<circle cx="244" cy="374" r="6" fill="#15110f" stroke="none"/></g>'
  function drawUniform(node) {
    node.querySelector('.baoUniform')?.remove()
    if (node.dataset.pose==='read' && node.dataset.outfit==='red-guard') svg(node,'baoUniform',uniform)
  }
  function drawExtras(node) {
    node.toggleAttribute('data-beret',worn.has('beret'))
    node.querySelector('.baoExtras')?.remove()
    if (!worn.size) return
    const pose = node.dataset.pose
    const [x,y,a] = bridges[pose]
    const tilt = pose==='retry' ? 'translate(-16 5) rotate(-12 254 110)' : ''
    const hat = worn.has('beret') ? '<g transform="'+tilt+'">'+beret+'</g>' : ''
    const height = pose==='read' ? .74 : 1
    const eyes = worn.has('shades') ? '<g transform="translate('+x+' '+y+') rotate('+a+') scale(.93 '+height+')">'+shades+'</g>' : ''
    svg(node,'baoExtras',hat+eyes)
  }
  function switches(picker,zh) {
    const row = document.createElement('div')
    row.className = 'baoExtrasRow'
    picker.append(row)
    for (const [id,en,cn,art,transform] of extras) {
      const label = zh ? cn : en
      const toggle = button(row,'baoToggle',label,()=>{
        if (worn.has(id)) worn.delete(id)
        else worn.add(id)
        try { localStorage.setItem(extraKey,JSON.stringify([...worn])) } catch {}
        toggle.setAttribute('aria-pressed',String(worn.has(id)))
        document.querySelectorAll('button.bao,button.baoOption,.miniBao').forEach(drawExtras)
      })
      toggle.dataset.accessory = id
      toggle.setAttribute('aria-pressed',String(worn.has(id)))
      svg(toggle,'baoExtraIcon','<g transform="'+transform+'">'+art+'</g>').setAttribute('viewBox','0 0 220 100')
      toggle.append(label)
    }
  }

  function drawClip(node) {
    node.querySelector('.baoClip')?.remove()
    if (!clip[1]) return
    const pose = node.dataset.pose
    const [x,y] = pose==='retry' ? [363,128] : pose==='speak' ? [398,171] : [392,162]
    const angle = pose==='retry' ? -12 : 9
    svg(node,'baoClip','<g transform="translate('+x+' '+y+') rotate('+angle+') scale(.88)">'+clip[4]+'</g>')
  }
  function finish(id,lang) {
    if (!valid(id) || studied.has(id)) return
    studied.add(id)
    try { localStorage.setItem(lessonsKey,JSON.stringify([...studied])) } catch {}
    dialog?.refresh()
    const earned = clips.find(([,n])=>n===studied.size)
    if (!earned) return
    if (dialog) return
    const badge = document.createElement('button')
    badge.type = 'button'
    badge.className = 'baoEarned'
    const name = earned[lang==='zh'?3:2]
    svg(badge,'baoIcon','<g transform="translate(52 52)">'+earned[4]+'</g>',104)
    badge.append(name+'  ›')
    badge.setAttribute('aria-label',lang==='zh' ? '已解锁发饰 · '+name : name+' unlocked. Open outfits')
    badge.onclick = () => { badge.remove(); document.querySelector('button.bao')?.click() }
    document.querySelector('.baoEarned')?.remove()
    document.body.append(badge)
    window.Torn?.tear(badge, {depth:4, step:7, rim:0})
    setTimeout(()=>badge.remove(),5000)
  }
  function accessories(picker, lang) {
    const zh = lang==='zh'
    switches(picker,zh)
    const title = document.createElement('div')
    title.className = 'baoClipTitle'
    title.setAttribute('role','status')
    const row = document.createElement('div')
    row.className = 'baoClips'
    row.setAttribute('role','group')
    row.setAttribute('aria-label',zh?'发饰':'Hair clips')
    const hint = document.createElement('div')
    hint.className = 'baoHint'
    picker.append(title,row,hint)
    const buttons = clips.map(item=>{
      const b = button(row,'baoPin',item[zh?3:2],()=>{
        if (item[1]>studied.size) return
        clip = item
        try { localStorage.setItem(clipKey,clip[0]) } catch {}
        document.querySelectorAll('button.bao,button.baoOption,.miniBao').forEach(drawClip)
        refresh()
      })
      b.dataset.clip = item[0]
      svg(b,'baoIcon','<g transform="translate(52 52)">'+item[4]+'</g>',104)
      b.append(document.createElement('small'))
      return b
    })
    function refresh() {
      const count = studied.size
      title.textContent = (zh?'发饰 · ':'Hair clips · ')+clip[zh?3:2]
      buttons.forEach((b,i)=>{
        const item = clips[i], locked = item[1]>count
        b.disabled = locked
        b.setAttribute('aria-pressed',String(item===clip))
        b.title = item[zh?3:2]+(locked ? (zh?' · 完成 '+item[1]+' 课':' · Finish '+item[1]+' lessons') : '')
        b.setAttribute('aria-label',b.title)
        b.lastChild.textContent = locked ? item[1] : ''
      })
      hint.textContent = count+' / 25  ·  '+(count===25 ? (zh?'已全部解锁':'All clips unlocked') :
        zh?'听完不同的每日一课即可解锁':'Finish different daily lines to unlock clips.')
    }
    refresh()
    return refresh
  }

  // The navigation stamps use the same poses and clothing as the large tutor.
  // All stamps inherit one sheet URL, even in a self-contained HTML export.
  let poseList
  function frame(node,i) {
    node.style.setProperty('--bao-x', (i % 4) * 100 / 3 + '%')
    node.style.setProperty('--bao-y', Math.floor(i / 4) * 50 + '%')
    node.dataset.pose = poseList[i].id
    drawUniform(node)
    drawClip(node)
    drawExtras(node)
  }
  function stamp(parent,id) {
    const node = document.createElement('span')
    node.className = 'miniBao'
    node.dataset.pose = id
    parent.append(node)
    if (poseList) {
      node.dataset.outfit = document.documentElement.dataset.outfit
      frame(node,poseList.findIndex(p=>p.id===id))
    }
  }

  function mount(parent, {outfits, poses}, {lang, ui, base}, initial='welcome', {sun=false}={}) {
    poseList = poses
    const outfit = () => outfits.find(o => o.id === choice) || outfits[0]
    const index = id => poses.findIndex(p => p.id === id)
    let pose = initial, voice, stopMotion
    const portrait = button(parent, 'bao', ui.baoOutfits, open)
    if (sun) {
      const rays = document.createElement('span')
      rays.className = 'sun'
      rays.setAttribute('aria-hidden','true')
      portrait.append(rays)
    }
    portrait.setAttribute('aria-haspopup','dialog')
    function dress(node, item) {
      // Only a listed outfit can supply a path. Offline exports carry their own images.
      const sheet = item.base ? outfits.find(o=>o.id===item.base) : item
      const src = sheet.image || new URL('bao/'+sheet.id+'.webp', base).href
      if (item.base) {
        const overlay = item.overlay || new URL('bao/'+item.id+'.svg',base).href
        node.style.setProperty('--bao-coat','url("'+overlay+'")')
      } else node.style.removeProperty('--bao-coat')
      node.style.setProperty('--bao-sheet', 'url("'+src+'")')
      if (item.id==='red-guard') {
        const bare = outfits[0].image || new URL('bao/schoolgirl.webp',base).href
        node.style.setProperty('--bao-hair','url("'+bare+'")')
      } else node.style.removeProperty('--bao-hair')
      node.dataset.outfit = item.id
    }
    function wear(item) {
      document.documentElement.dataset.outfit = item.id
      dress(portrait, item)
      drawUniform(portrait)
      const page = portrait.closest('.sheet')
      if (page && page.dataset.outfit !== item.id) {
        dress(page,item)
        for (const icon of page.querySelectorAll('.miniBao')) {
          icon.dataset.outfit = item.id
          frame(icon,index(icon.dataset.pose))
        }
      }
      portrait.title = ui.baoOutfits+' · '+item[lang]
      portrait.setAttribute('aria-label', portrait.title)
    }
    function open() {
      if (dialog) return
      document.querySelector('.baoEarned')?.remove()
      const picker = document.createElement('dialog')
      dialog = picker
      picker.className = 'baoPicker'
      picker.setAttribute('aria-labelledby','baoTitle')
      const paper = document.createElement('div')
      paper.className = 'tornPaper'
      paper.setAttribute('aria-hidden','true')
      const sheet = document.createElement('div')
      sheet.className = 'baoSheet'
      picker.append(paper, sheet)
      const title = document.createElement('h2')
      const words = document.createElement('span')
      words.id = 'baoTitle'
      words.textContent = ui.baoOutfits
      title.append(words)
      sheet.append(title)
      button(title,'baoClose',ui.close,close).textContent = '×'
      const options = document.createElement('div')
      options.className = 'baoOptions'
      sheet.append(options)
      const previews = outfits.map(item => {
        const selected = item.id === outfit().id
        const option = button(options, 'baoOption', item[lang], () => {
          choice = item.id
          try { localStorage.setItem(key, choice) } catch {}
          // A chapter page can have a tutor and several section illustrations.
          // Only notify portraits that still belong to the visible document.
          for (const node of document.querySelectorAll('button.bao')) {
            wearers.get(node)?.(item)
          }
          close()
        })
        option.setAttribute('aria-pressed',String(selected))
        option.autofocus = selected
        const label = document.createElement('span')
        label.textContent = (selected ? '✓  ' : '') + item[lang]
        option.append(label)
        dress(option, item)
        return option
      })
      const controls = document.createElement('div')
      controls.className = 'baoPoses'
      sheet.append(controls)
      button(controls,'baoStep',ui.prevPose,()=>step(-1)).textContent = '‹'
      const caption = document.createElement('span')
      caption.setAttribute('role','status')
      controls.append(caption)
      button(controls,'baoStep',ui.nextPose,()=>step(1)).textContent = '›'
      // Preview independently. Browsing poses must not advance the lesson or the date.
      let i = index(voice || pose)
      function step(delta) {
        i = (i + delta + poses.length) % poses.length
        previews.forEach(node => frame(node, i))
        caption.textContent = poses[i][lang]+'   ·   '+(i+1)+' / '+poses.length
      }
      step(0)
      picker.refresh = accessories(sheet, lang)
      picker.onkeydown = e => {
        e.stopPropagation()
        if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
          e.preventDefault()
          step(e.key === 'ArrowLeft' ? -1 : 1)
        }
      }
      picker.oncancel = e => { e.preventDefault(); close() }
      picker.onclick = e => {
        if (e.target !== picker) return
        const r = picker.getBoundingClientRect()
        if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) close()
      }
      document.body.append(picker)
      picker.showModal()
      window.Torn?.tear(paper, {edges:'tb', depth:7, step:11, rim:3})
      window.Torn?.tear(title, {edges:'lr', depth:6, step:6, rim:0})
    }
    wearers.set(portrait, wear)
    wear(outfit())
    frame(portrait, index(pose))
    // Audio briefly takes priority. The writing exercise can progress while
    // a syllable plays, so restore the current pose, not a stale snapshot.
    return { portrait, open,
      show(id) { pose = id; if (!voice) frame(portrait, index(id)) },
      finish(id) { finish(id,lang) },
      speaking(id,media,cues=[]) {
        stopMotion?.()
        voice = id
        frame(portrait, index(voice || pose))
        stopMotion = animate(portrait,voice,media,cues)
      }
    }
  }
  return {mount, close, stamp}
})()
