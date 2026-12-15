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
  function mount(parent, {outfits, poses}, {lang, ui, base}, initial='welcome') {
    const outfit = () => outfits.find(o => o.id === choice) || outfits[0]
    const index = id => poses.findIndex(p => p.id === id)
    let pose = initial, voice
    const portrait = button(parent, 'bao', ui.baoOutfits, open)
    portrait.setAttribute('aria-haspopup','dialog')
    function dress(node, item) {
      // Only a listed outfit can supply a path. Offline exports carry their own images.
      const src = item.image || new URL('bao/'+item.id+'.webp', base).href
      node.style.setProperty('--bao-sheet', 'url("'+src+'")')
      node.dataset.outfit = item.id
    }
    function frame(node, i) {
      node.style.setProperty('--bao-x', (i % 4) * 100 / 3 + '%')
      node.style.setProperty('--bao-y', Math.floor(i / 4) * 50 + '%')
      node.dataset.pose = poses[i].id
    }
    function wear(item) {
      document.documentElement.dataset.outfit = item.id
      dress(portrait, item)
      portrait.title = ui.baoOutfits+' · '+item[lang]
      portrait.setAttribute('aria-label', portrait.title)
    }
    function open() {
      if (dialog) return
      const picker = document.createElement('dialog')
      dialog = picker
      picker.className = 'baoPicker'
      picker.setAttribute('aria-labelledby','baoTitle')
      const title = document.createElement('h2')
      title.id = 'baoTitle'
      title.textContent = ui.baoOutfits
      picker.append(title)
      button(title,'baoClose',ui.close,close).textContent = '×'
      const options = document.createElement('div')
      options.className = 'baoOptions'
      picker.append(options)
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
      picker.append(controls)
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
    }
    wearers.set(portrait, wear)
    wear(outfit())
    frame(portrait, index(pose))
    // Audio briefly takes priority. The writing exercise can progress while
    // a syllable plays, so restore the current pose, not a stale snapshot.
    return { portrait, open,
      show(id) { pose = id; if (!voice) frame(portrait, index(id)) },
      speaking(id) { voice = id; frame(portrait, index(voice || pose)) }
    }
  }
  return {mount, close}
})()
