// The book and practice queue have their own cursors. Neither changes the daily date.
window.Course = (() => {
  const readingKey = 'dazibao.course.reading.v1'
  const practiceKey = 'dazibao.course.practice.v1'
  const pageSize = 40
  const pad = n => String(n).padStart(2,'0')
  const han = ch => /[一-鿿]/.test(ch)
  const normalize = s => s.toLowerCase().normalize('NFD')
    .replace(/u\u0308/g,'v').replace(/[\u0300-\u036f]/g,'').trim()
  const mode = route => {
    if (route.view === 'daily') return 'daily'
    return ['chapters','passage','end','word'].includes(route.view) ? 'chapters' : 'characters'
  }

  // Local storage can be blocked for a standalone page. In that case the same
  // in-memory model works until reload. Never send or store handwriting paths.
  function library(raw) {
    const {chapters,cards,extra,dailyExamples} = raw
    const entries = chapters.flatMap(c => c.quotes.map((q,i) => ({q,c,i})))
    const positions = new Map(entries.map(({q},i)=>[q.id,i]))
    const chars = Object.keys(cards), all = new Set(chars)
    let available = true
    function load(key) {
      let raw
      try { raw = localStorage.getItem(key) }
      catch { available = false; return {} }
      try { return JSON.parse(raw) || {} }
      catch { return {} }
    }
    function save(key, value) {
      try { localStorage.setItem(key,JSON.stringify(value)) }
      catch { available = false }
    }
    const saved = load(readingKey), record = load(practiceKey)
    const valid = (ids,set) => new Set(Array.isArray(ids) ? ids.filter(ch=>set.has(ch)) : [])
    const read = valid(saved.read,positions)
    const done = valid(record.done,all)
    const weak = valid(record.weak,all)
    const book = {
      id:positions.has(saved.id) ? saved.id : null,
      scroll:Number.isFinite(saved.scroll) ? Math.max(0,saved.scroll) : 0,
      pinyin:saved.pinyin === true,
      translate:saved.translate !== false,
      finished:saved.finished === true && read.size === entries.length
    }
    const practice = {cursor:all.has(record.cursor) ? record.cursor : null}
    function saveBook() { save(readingKey,{...book,read:[...read]}) }
    function savePractice() { save(practiceKey,{...practice,done:[...done],weak:[...weak]}) }
    function reset() {
      practice.cursor = null
      done.clear()
      weak.clear()
      try { localStorage.removeItem(practiceKey) }
      catch { available = false }
    }
    // Start just past the current card. A skip leaves that card in the queue.
    function next(ch) {
      const start = chars.indexOf(ch)
      for (let i=1;i<=chars.length;i++) {
        const c = chars[(start+i)%chars.length]
        if (!done.has(c)) return c
      }
      return null
    }
    return {chapters,cards,extra,dailyExamples,entries,positions,chars,book,practice,read,done,weak,
      next,saveBook,savePractice,reset,available:()=>available}
  }

  let pending
  async function show(ctx) {
    const {root,panel,route,ui,lang,el,button,go,tutor} = ctx
    if (!pending) pending = ctx.json('course').then(library).catch(err=>{pending=null; throw err})
    const data = await pending
    if (!panel.isConnected || !panel.classList.contains('course')) return
    const {chapters,cards,entries,positions,book,read,done,weak,chars,practice} = data
    const zh = lang === 'zh'
    const title = c => zh ? c.zhTitle : c.enTitle
    const number = n => n.toLocaleString(zh ? 'zh-CN' : 'en-US')
    const chapter = c => zh ? '第'+c.n+'章' : ui.chapter+' '+pad(c.n)
    const ratio = (a,b) => number(a)+' / '+number(b)
    const daily = () => go({view:'daily'})
    const contents = () => go({view:'chapters'})
    const deck = () => go({view:'characters'})
    const resume = () => passage(positions.get(book.id) ?? 0,book.scroll)
    const count = q => q.c.quotes.length
    const info = ch => data.extra[ch] || ctx.chars[ch]
    ctx.back(daily)

    function setScroll(y,focus) {
      if (focus) focus.focus({preventScroll:true})
      root.scrollTop = y || 0
    }
    function heading(parent, cn, en) {
      const heading = el(parent,'div','heading')
      el(heading,'h1','',cn).lang = 'zh-CN'
      if (!zh) el(heading,'strong','',en)
    }
    function art(parent,pose) {
      const picture = el(parent,'div','courseArt')
      el(picture,'div','sun').setAttribute('aria-hidden','true')
      tutor(picture,pose)
    }
    function progress(parent,label,a,b) {
      const row = el(parent,'div','progressRow')
      el(row,'strong','',label)
      const meter = el(row,'progress','')
      meter.max = b
      meter.value = a
      meter.setAttribute('aria-label',label)
      el(row,'span','',ratio(a,b))
    }
    function notice() {
      el(panel,'p','saveNote',data.available() ? ui.savedHere : ui.storageOff)
    }
    function search(parent,label,update) {
      const wrap = el(parent,'div','courseSearch')
      const input = el(wrap,'input','')
      input.type='search'
      input.placeholder=label
      input.setAttribute('aria-label',label)
      input.autocomplete='off'
      input.spellcheck=false
      input.value = route.query || ''
      const clear = button(wrap,'plain','×',()=>{
        input.value=''
        change()
        input.focus()
      },ui.clearSearch)
      function change() {
        route.query = input.value
        route.page = 0
        clear.hidden = !input.value
        update()
      }
      clear.hidden = !input.value
      input.oninput = change
      input.onkeydown = e=>{
        if (e.key==='Escape' && input.value) {
          e.preventDefault()
          e.stopPropagation()
          input.value=''
          change()
        }
      }
    }
    function pager(parent,page,length,change) {
      const bar = el(parent,'div','pageBar')
      const start = page*pageSize
      button(bar,'arrow','‹',()=>change(page-1),ui.previousPage).disabled = page===0
      el(bar,'span','',number(start+1)+'–'+number(Math.min(length,start+pageSize))+' / '+number(length))
      button(bar,'arrow','›',()=>change(page+1),ui.nextPage).disabled = start+pageSize >= length
    }

    function index() {
      const hero = el(panel,'div','courseHero')
      const intro = el(hero,'div','heroText')
      heading(intro,'章节目录',ui.chapterIndex)
      const last = entries[positions.get(book.id)]
      const detail = last && !book.finished
        ? chapter(last.c)+'  ·  '+ratio(last.i+1,count(last))
        : chapters.length+' '+(zh?'章':ui.chapters.toLowerCase())+'  ·  '+entries.length+' '+ui.passages
      el(intro,'p','chapterDetail',detail)
      const text = book.finished ? ui.fromStart : last ? ui.continueReading : ui.startReading
      button(intro,'primary readOn',text+'  →',book.finished ? ()=>passage(0) : resume)
      art(hero,last && !book.finished ? 'teach' : 'read')
      progress(panel,ui.readCount,read.size,entries.length)
      search(panel,ui.bookSearch,draw)
      const list = el(panel,'div','chapterList')
      function draw() {
        list.replaceChildren()
        const query = normalize(route.query || '')
        const included = c => normalize(c.enTitle+' '+c.zhTitle).includes(query) ||
          [String(c.n),pad(c.n)].includes(query)
        const matches = chapters.filter(included)
        for (const c of matches) {
          if (!query && c.n>1 && (c.n-1)%8===0) {
            const divider = el(list,'div','chapterDivider')
            el(divider,'strong','',pad(c.n)+' — '+pad(Math.min(chapters.length,c.n+7)))
            tutor(divider,['welcome','class','write','read'][(c.n-1)/8-1])
          }
          const current = last?.c === c && !book.finished
          const finished = c.quotes.filter(q=>read.has(q.id)).length
          const row = button(list,'chapterRow','',()=>{
            route.scroll = root.scrollTop
            route.focus = c.n
            passage(positions.get(c.quotes[0].id),0,route)
          })
          row.dataset.chapter = c.n
          if (current) row.setAttribute('aria-current','location')
          el(row,'span','chapterNumber',pad(c.n))
          const label = el(row,'span','chapterTitle')
          el(label,'b','',title(c))
          if (!zh) el(label,'small','',c.zhTitle).lang='zh-CN'
          const mark = finished === c.quotes.length ? '✓ ' : current ? '★ ' : ''
          el(row,'span','chapterCount',mark+finished+'/'+c.quotes.length)
          el(row,'span','chevron','›').setAttribute('aria-hidden','true')
        }
        if (!query) return
        const hits = entries.filter(({q}) => [q.zh,q.en].some(r=>normalize(r.text+' '+r.source).includes(query)))
        if (!hits.length && !matches.length) el(list,'p','empty',ui.no_matches)
        if (!hits.length) return
        const page = route.page || 0
        pager(list,page,hits.length,p=>{route.page=p;draw()})
        for (const {q,c,i} of hits.slice(page*pageSize,(page+1)*pageSize)) {
          const row = button(list,'resultRow','',()=>{
            route.scroll=root.scrollTop
            passage(positions.get(q.id),0,route)
          })
          el(row,'small','',pad(c.n)+' · '+title(c)+'  /  '+(i+1))
          const value = [q.zh.text,q.en.text,q.zh.source,q.en.source].find(s=>normalize(s).includes(query)) || q.zh.text
          const start = Math.max(0,normalize(value).indexOf(query)-15)
          el(row,'span','',(start?'…':'')+value.slice(start,start+85)+(start+85<value.length?'…':''))
        }
      }
      draw()
      notice()
      setScroll(route.scroll,list.querySelector('[data-chapter="'+route.focus+'"]'))
    }

    function passage(index,scroll=0,from={view:'chapters'}) {
      return go({view:'passage',index,scroll,from})
    }
    function readPage() {
      const {index,from} = route
      const {q,c,i} = entries[index]
      const last = index===entries.length-1
      const firstInChapter = i===0, lastInChapter = i===c.quotes.length-1
      const back = () => go(from)
      const move = delta => {
        if (delta<0 && !index) return
        if (delta>0) {
          read.add(q.id)
          data.saveBook()
          if (last) {
            book.finished = read.size===entries.length
            data.saveBook()
            return go({view:'end'})
          }
        }
        return passage(index+delta,0,from)
      }
      ctx.back(back)
      ctx.key(move)
      book.id = q.id
      book.finished = false
      panel.dataset.passage = q.id
      const bar = el(panel,'div','readingBar')
      button(bar,'plain back','‹  '+ui.chapters,back)
      el(bar,'span','folio',ratio(index+1,entries.length))
      button(bar,'arrow','‹',()=>move(-1),ui.previousPassage).disabled = !index
      button(bar,'arrow','›',()=>move(1),last ? ui.finish : ui.nextPassage)
      const titleBar = el(panel,'div','passageTitle')
      const label = el(titleBar,'div','')
      el(label,'strong','',chapter(c)+'  ·  '+ratio(i+1,c.quotes.length))
      el(label,'h1','',title(c))
      tutor(titleBar,firstInChapter?'welcome':lastInChapter?'complete':'read')
      const controls = el(panel,'div','readingTools')
      function toggle(name,key) {
        const control = button(controls,'plain',name,()=>{
          book[key] = !book[key]
          sync()
          data.saveBook()
        })
        function sync() {
          panel.classList.toggle(key,book[key])
          control.setAttribute('aria-pressed',String(book[key]))
        }
        sync()
      }
      toggle(ui.pinyin,'pinyin')
      toggle(ui.translation,'translate')
      const copy = button(controls,'plain copy',ui.copy,async ()=>{
        try { await ctx.host.copyPassage(q); ctx.mark(copy,'copied',ui.copied) }
        catch { ctx.message(ui.copyError) }
      })
      const text = el(panel,'div','passageText')
      text.lang = 'zh-CN'
      let pos = 0
      for (const ch of q.zh.text) {
        if (!han(ch)) { text.append(ch); continue }
        const at = pos++, variant = q.variants[at] || 0
        const reading = cards[ch][variant]
        const btn = button(text,'glyph','',()=>{
          route.scroll = root.scrollTop
          route.focus = at
          go({view:'word',ch,variant,from:route})
        },ch+' '+reading.py)
        btn.dataset.pos=at
        el(btn,'span','tone'+reading.audio.slice(-1),reading.py)
        el(btn,'b','',ch)
      }
      el(panel,'p','sourceZh',q.zh.source).lang='zh-CN'
      const en = el(panel,'div','passageEnglish')
      en.lang = 'en'
      el(en,'p','',q.en.text)
      el(en,'small','',q.en.source)
      const turn = el(panel,'div','turnPage')
      button(turn,'outline prevPassage','‹  '+(firstInChapter && index ? ui.previousChapter : ui.previousPassage),
        ()=>move(-1)).disabled=!index
      button(turn,'primary nextPassage',(last?ui.finish:lastInChapter?ui.nextChapter:ui.nextPassage)+'  ›',()=>move(1))
      setScroll(route.scroll,text.querySelector('[data-pos="'+route.focus+'"]'))
      function record() {
        route.scroll = book.scroll = root.scrollTop
        data.saveBook()
      }
      record()
      // Record scrolling at the end of a gesture, or as the reader leaves.
      let timer
      root.onscroll = ()=>{ clearTimeout(timer); timer=setTimeout(record,140) }
      const flush = ()=>{clearTimeout(timer);record()}
      window.addEventListener('pagehide',flush)
      ctx.exit(()=>{window.removeEventListener('pagehide',flush);flush()})
    }

    function finish(bookEnd,review=false) {
      const hero = el(panel,'div','courseHero finished')
      const intro = el(hero,'div','heroText')
      const label = bookEnd ? (book.finished?ui.finishedBook:ui.bookEnd) : review ? ui.reviewDone : ui.practiceComplete
      heading(intro,bookEnd ? '卷终' : '练习完成',label)
      if (zh) el(intro,'p','',label)
      el(intro,'p','chapterDetail',bookEnd ? ratio(read.size,entries.length) : ratio(done.size,chars.length))
      button(intro,'primary',bookEnd?ui.chapters:ui.characters,bookEnd?contents:deck)
      art(hero,'complete')
      if (bookEnd) {
        const unread=entries.findIndex(({q})=>!read.has(q.id))
        button(panel,'plain restart',unread<0?ui.fromStart:ui.continueReading,()=>passage(Math.max(0,unread)))
      } else if (weak.size) {
        button(panel,'plain restart',ui.reviewAgain+' · '+weak.size,startReview)
      }
      ctx.back(bookEnd?contents:deck)
    }

    function drill(ch,from={view:'characters'},review=null) {
      if (!ch) return go({view:'practiceEnd',review:Boolean(review)})
      return go({view:'drill',ch,from,review})
    }
    function startReview() {
      const queue = [...weak]
      return drill(queue[0],{view:'characters'},queue)
    }
    function overview() {
      const hero = el(panel,'div','courseHero')
      const intro = el(hero,'div','heroText')
      heading(intro,'汉字练习',ui.practice)
      const current = practice.cursor
      const first = current && !done.has(current) ? current : data.next(current)
      const start = current || done.size ? ui.resumePractice : ui.startPractice
      el(intro,'p','chapterDetail',first ? number(chars.length)+' '+(zh?'个汉字':ui.characters.toLowerCase()) : ui.practiceComplete)
      if (first) button(intro,'primary startPractice',start+'  →',()=>drill(first,route))
      else button(intro,'primary startPractice',ui.practiceComplete+'  ✓',()=>finishScreen())
      function finishScreen() { go({view:'practiceEnd'}) }
      art(hero,'write')
      progress(panel,ui.practiceProgress,done.size,chars.length)
      const tools = el(panel,'div','deckTools')
      button(tools,'plain review',ui.review+'  ·  '+weak.size,startReview).disabled=!weak.size
      const reset = button(tools,'plain reset',ui.practiceReset,confirm)
      reset.disabled = !current && !done.size && !weak.size
      const confirmation = el(panel,'div','confirmation')
      confirmation.hidden = true
      function cancel() {
        confirmation.hidden = true
        reset.setAttribute('aria-expanded','false')
        reset.focus()
        ctx.back(daily)
      }
      function confirm() {
        if (!confirmation.hidden) { cancel(); return }
        confirmation.replaceChildren()
        el(confirmation,'div','tornPaper').setAttribute('aria-hidden','true')
        confirmation.hidden = false
        reset.setAttribute('aria-expanded','true')
        el(confirmation,'p','',ui.confirmReset)
        button(confirmation,'outline cancel',ui.cancel,cancel).focus()
        button(confirmation,'red confirmReset',ui.reset,()=>{data.reset();deck()})
        ctx.back(cancel)
      }
      search(panel,ui.cardSearch,draw)
      const list = el(panel,'div','characterList')
      function draw() {
        list.replaceChildren()
        const query = normalize(route.query || '')
        const matches = query ? chars.filter(ch=>ch===query || cards[ch].some(r=>
          normalize(r.py).includes(query) || normalize(r.meaning).includes(query))) : chars
        if (!matches.length) { el(list,'p','empty',ui.no_matches); return }
        const page = Math.min(route.page || 0,Math.ceil(matches.length/pageSize)-1)
        pager(list,page,matches.length,p=>{route.page=p;draw()})
        const grid = el(list,'div','characterGrid')
        for (const ch of matches.slice(page*pageSize,(page+1)*pageSize)) {
          const label = ch+' '+cards[ch][0].py+(weak.has(ch)?' '+ui.review:done.has(ch)?' '+ui.complete:'')
          const cell = button(grid,'entry',ch,()=>{
            route.scroll=root.scrollTop
            route.focus=ch
            drill(ch,route)
          },label)
          cell.lang='zh-CN'
          cell.dataset.char=ch
          if (weak.has(ch)) cell.classList.add('weak')
          else if (done.has(ch)) cell.classList.add('learnt')
          if (current === ch) cell.setAttribute('aria-current','location')
        }
      }
      draw()
      notice()
      setScroll(route.scroll,list.querySelector('[data-char="'+route.focus+'"]'))
    }

    function example(parent, ch, reading) {
      const [id,pos] = reading.example
      const entry = entries[positions.get(id)]
      const source = entry?.q || data.dailyExamples[id]
      const chars = Array.from(source.zh.text)
      let left = 0
      const at = chars.findIndex(c=>han(c) && left++ === pos)
      const begin = Math.max(0,at-8), end = Math.min(chars.length,at+9)
      const sample = button(parent,'example','',open)
      sample.lang='zh-CN'
      sample.title=ui.example
      sample.setAttribute('aria-haspopup','dialog')
      sample.append((begin?'…':'') + chars.slice(begin,at).join(''))
      el(sample,'mark','',ch)
      sample.append(chars.slice(at+1,end).join('')+(end<chars.length?'…':''))
      // Reading the example must not change the book cursor, the practice
      // queue or a writing exercise in progress underneath it.
      function open() {
        const dialog = el(panel,'dialog','sampleBox')
        el(dialog,'div','tornPaper').setAttribute('aria-hidden','true')
        const bar = el(dialog,'div','sampleHeader')
        const title = entry ? chapter(entry.c)+'  ·  '+(entry.i+1) : ui.daily
        el(bar,'strong','',ui.example+'  /  '+title).id='sampleTitle'
        dialog.setAttribute('aria-labelledby','sampleTitle')
        const close = ()=>dialog.close()
        button(bar,'plain x','×',close,ui.close)
        const body = el(dialog,'div','sampleBody')
        const line = el(body,'p','sampleChinese')
        line.lang='zh-CN'
        line.append(chars.slice(0,at).join(''))
        const focus = el(line,'mark','',ch)
        line.append(chars.slice(at+1).join(''))
        el(body,'small','sourceZh',source.zh.source).lang='zh-CN'
        const en = el(body,'div','passageEnglish')
        en.lang='en'
        el(en,'p','',source.en.text)
        el(en,'small','',source.en.source)
        dialog.onclose = ()=>{
          if (panel.isConnected) ctx.back(()=>go(route.from))
          dialog.remove()
        }
        dialog.onclick = e=>{if(e.target===dialog)close()}
        ctx.back(close)
        dialog.showModal()
        body.scrollTop = Math.max(0,focus.offsetTop-body.clientHeight/3)
      }
    }
    function study() {
      const {ch,from,review} = route
      const drillMode = route.view === 'drill'
      const readings = cards[ch]
      const reading = readings[route.variant || 0]
      let counter, nextButton, againButton, attempted = false
      function updateCounter() {
        counter.textContent = ratio(done.size,chars.length)
        counter.setAttribute('aria-label',ui.practiceProgress+' '+counter.textContent)
      }
      if (drillMode && !review) {
        practice.cursor = ch
        data.savePractice()
      }
      function feedback(misses) {
        if (!drillMode) return
        attempted = true
        done.add(ch)
        if (misses) weak.add(ch)
        else weak.delete(ch)
        data.savePractice()
        updateCounter()
        ctx.mark(nextButton,'next',ui.nextCard)
        againButton.setAttribute('aria-pressed',String(weak.has(ch)))
      }
      function advance(action) {
        if (action==='learn' && !attempted) {
          done.add(ch)
          weak.delete(ch)
        } else if (action==='again') {
          weak.add(ch)
        }
        const queue = review?.slice(1)
        const next = review ? queue[0] : data.next(ch)
        if (!review) practice.cursor = next || ch
        data.savePractice()
        if (next === ch && !review) return deck()
        return drill(next,from,queue)
      }
      if (drillMode) ctx.key(delta=>delta>0 ? advance('skip') : go(from))
      return ctx.card(ch,reading,info(ch),{
        back:()=>go(from),
        title:drillMode ? (review ? ui.review : ui.practice) : ui.character,
        header(bar) {
          if (!drillMode) return
          bar.querySelector('strong').textContent = review ? ui.review : ui.characters
          counter = el(bar,'span','folio')
          counter.setAttribute('role','status')
          updateCounter()
        },
        readings(parent) {
          if (readings.length<2) return
          const choices = el(parent,'div','chooseReading')
          choices.setAttribute('role','group')
          choices.setAttribute('aria-label',ui.readings)
          readings.forEach((r,variant)=>{
            const b = button(choices,'pronunciation',r.py,()=>go({...route,variant}))
            b.setAttribute('aria-pressed',String(r===reading))
          })
        },
        extra(notes,container) {
          if (!drillMode) return
          container.classList.add('drill')
          example(notes,ch,reading)
          const grade = el(container,'div','grade')
          againButton = button(grade,'outline again',ui.reviewLater,()=>advance('again'))
          againButton.setAttribute('aria-pressed',String(weak.has(ch)))
          button(grade,'plain skip',ui.skip,()=>advance('skip'))
          nextButton = button(grade,'primary known',(done.has(ch) && !review ? ui.nextCard : ui.gotIt)+'  ›',()=>advance('learn'))
        },
        missed() {
          if (!drillMode) return
          weak.add(ch)
          againButton.setAttribute('aria-pressed','true')
          data.savePractice()
        },
        completed:feedback
      })
    }

    switch (route.view) {
      case 'chapters': return index()
      case 'passage': return readPage()
      case 'word': return study()
      case 'end': return finish(true)
      case 'characters': return overview()
      case 'drill': return study()
      case 'practiceEnd': return finish(false,route.review)
      default: return daily()
    }
  }

  return {mode,show}
})()
