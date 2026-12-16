// "Say it": simple English sound-alikes for pinyin, for readers who do not
// know Mandarin. They are approximations on purpose. The pinyin stays the
// real spelling. A child must be able to read every respelling and tip.
// tools/check-say.mjs checks every syllable in the lessons and cards.
window.Say = (() => {
  // ---- Settings: edit the wording here. Keep each tip to one short sentence.
  const TONES = {
    1: {name:'High and flat', tip:'Hold it high and flat, like singing one long note.'},
    2: {name:'Goes up', tip:'Go up, like asking “Huh?”'},
    3: {name:'Dips low', tip:'Go low. When you say it alone, let your voice rise again.'},
    4: {name:'Drops', tip:'Drop fast and firm, like saying “No!”'},
    0: {name:'Light', tip:'Say it short and light. Do not push.'}
  }
  const TIPS = {
    x:   {show:'x',  tip:'For x, say “sh” with your tongue tip behind your bottom teeth.'},
    q:   {show:'q',  tip:'For q, say “ch” with your tongue tip behind your bottom teeth.'},
    j:   {show:'j',  tip:'For j, say “j” as in “jeep” with your tongue tip behind your bottom teeth.'},
    zh:  {show:'zh', tip:'zh sounds like “j” in “jug”. Curl your tongue back.'},
    ch:  {show:'ch', tip:'ch sounds like “ch” in “chop”. Curl your tongue back.'},
    sh:  {show:'sh', tip:'sh sounds like “sh” in “shop”. Curl your tongue back.'},
    r:   {show:'r',  tip:'r is a soft “r”, close to the “s” in “measure”.'},
    z:   {show:'z',  tip:'z sounds like “ds” at the end of “kids”.'},
    c:   {show:'c',  tip:'c sounds like “ts” at the end of “cats”.'},
    buzz:{show:'zi ci si', tip:'After z, c or s, keep your tongue still and let your voice buzz for the i.'},
    curl:{show:'zhi chi shi ri', tip:'Keep your tongue curled back for the i, like the “ir” in “shirt”.'},
    v:   {show:'ü',  tip:'Say “ee” and round your lips for ü. After j, q, x and y, this sound is written u.'},
    a:   {show:'a',  tip:'Say “ah” as in “father”.'},
    an:  {show:'an', tip:'Say “ah” and touch your tongue tip behind your top teeth for n.'},
    ang: {show:'ang',tip:'Say “ah” and end with the “ng” in “sing”.'},
    o:   {show:'o',  tip:'Round your lips for a quick “w” before the “aw” in “saw”.'},
    i:   {show:'i',  tip:'Say “ee” as in “see”.'},
    in:  {show:'in', tip:'Say “een” as in “green”.'},
    ing: {show:'ing',tip:'Say “ee” and end with the “ng” in “sing”.'},
    u:   {show:'u',  tip:'The u in fú and wù sounds like “oo” in “food”.'},
    e:   {show:'e',  tip:'e sounds like “uh”, as in “huh”. It is never “ee”.'},
    en:  {show:'en', tip:'en sounds like “un” in “fun”.'},
    eng: {show:'eng',tip:'eng sounds like “ung” in “lung”.'},
    ong: {show:'ong',tip:'ong sounds like “oong”, with round lips.'},
    ao:  {show:'ao', tip:'ao sounds like “ow” in “cow”.'},
    ou:  {show:'ou', tip:'ou sounds like “oh”.'},
    ai:  {show:'ai', tip:'ai sounds like “eye”.'},
    ei:  {show:'ei', tip:'ei sounds like “ay” in “say”.'},
    ui:  {show:'ui', tip:'ui sounds like “way”.'},
    iu:  {show:'iu', tip:'iu sounds like “yo”.'},
    ie:  {show:'ie, ye', tip:'Slide from “y” to the “e” in “bed”.'},
    ian: {show:'ian',tip:'ian sounds like “yen”.'},
    yan: {show:'yan',tip:'yan sounds like “yen”.'},
    uo:  {show:'uo, wo', tip:'Slide from “w” to the “aw” in “saw”.'},
    un:  {show:'un', tip:'un sounds like “wun”, close to “one”.'},
    er:  {show:'er', tip:'Say the “er” in “her” with your tongue curled up.'}
  }
  // The respelling of each final. Keys use v for ü.
  const FINALS = {
    a:'ah', o:'waw', e:'uh', 'ê':'eh', ai:'eye', ei:'ay', ao:'ow', ou:'oh',
    an:'ahn', en:'un', ang:'ahng', eng:'ung', ong:'oong', er:'er',
    i:'ee', ia:'yah', io:'yaw', ie:'yeh', iao:'yow', iu:'yoh', ian:'yen', in:'een',
    iang:'yahng', ing:'eeng', iong:'yoong',
    u:'oo', ua:'wah', uo:'waw', uai:'why', ui:'way', uan:'wahn', un:'wun',
    uang:'wahng', ueng:'wung',
    v:'yoo', ve:'yweh', van:'ywen', vn:'yoon'
  }
  // Most endings have a matching tip. Share one tip for the same vowel
  // after a glide, e.g. the “ang” in bāng, jiāng and guāng.
  const FINAL_TIPS = {ia:'a', ua:'a', uan:'an', iang:'ang', uang:'ang',
    iong:'ong', iao:'ao', uai:'ai', ve:'v', van:'v', vn:'v'}
  const WRITTEN_TIPS = {you:'ou', wei:'ei', wen:'en', weng:'eng', yan:'yan'}
  const INITIALS = {b:'b', p:'p', m:'m', f:'f', d:'d', t:'t', n:'n', l:'l', g:'g', k:'k', h:'h',
    j:'j', q:'ch', x:'sh', zh:'j', ch:'ch', sh:'sh', r:'r', z:'dz', c:'ts', s:'s'}
  const INITIAL_TIPS = new Set(['x','q','j','zh','ch','sh','r','z','c'])
  const AOW = new Set(['b','m','t','l','r','s','sh'])
  // ---- End of settings.

  const MARKS = 'āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ'
  const PLAIN = 'aeiouv'
  const Y = {yi:'i', ya:'ia', yo:'io', ye:'ie', yao:'iao', you:'iu', yan:'ian', yin:'in', yang:'iang',
    ying:'ing', yong:'iong', yu:'v', yue:'ve', yuan:'van', yun:'vn'}
  const W = {wu:'u', wa:'ua', wo:'uo', wai:'uai', wei:'ui', wan:'uan', wen:'un', wang:'uang', weng:'ueng'}
  const ORDER = ['zh','ch','sh','b','p','m','f','d','t','n','l','g','k','h','j','q','x','r','z','c','s']

  // Split one pinyin syllable. Returns null for a spelling it does not know.
  function parse(pinyin) {
    let tone = 0, base = ''
    for (const ch of pinyin.normalize('NFC').toLowerCase()) {
      const i = MARKS.indexOf(ch)
      if (i >= 0) { tone = i % 4 + 1; base += PLAIN[Math.floor(i / 4)] }
      else base += ch === 'ü' ? 'v' : ch
    }
    if (!/^[a-zê]+$/.test(base)) return null
    let r = false
    if (base.length > 2 && base.endsWith('r') && base !== 'er') { r = true; base = base.slice(0, -1) }
    let initial = '', final = base, written = null
    if (Y[base]) { final = Y[base]; written = base }
    else if (W[base]) { final = W[base]; written = base }
    else {
      initial = ORDER.find(i => base.startsWith(i)) || ''
      final = base.slice(initial.length)
      // After j, q and x, a written u is always ü.
      if (initial && 'jqx'.includes(initial) && final.startsWith('u')) final = 'v' + final.slice(1)
      // Some sources write lüe and nüe without the dots.
      if ((initial === 'l' || initial === 'n') && final === 'ue') final = 've'
    }
    if (!(final in FINALS)) return null
    return {initial, final, tone, r, written}
  }

  // The tone that the reader hears can differ from the written tone.
  function spell(pinyin, heard) {
    const p = parse(pinyin)
    if (!p) return null
    const tone = Number.isInteger(heard) ? heard : p.tone
    const {initial, final} = p
    const tips = []
    if (INITIAL_TIPS.has(initial)) tips.push(initial)
    let sound
    if (final === 'i' && ['z','c','s'].includes(initial)) {
      sound = {z:'dzz', c:'tss', s:'sss'}[initial]
      tips.push('buzz')
    } else if (final === 'i' && ['zh','ch','sh','r'].includes(initial)) {
      sound = {zh:'jir', ch:'chir', sh:'shir', r:'rir'}[initial]
      tips.push('curl')
    } else {
      let tail = FINALS[final]
      if (p.written === 'wu') tail = 'woo'
      // English reads -ye after a consonant as “eye”: bye, dye, lye.
      if (initial && tail === 'eye') tail = 'ye'
      if (initial && tail === 'why') tail = 'wye'
      // “low”, “show” and “bow” read as “oh”. Use “aow” where -ow makes such a word.
      if (final === 'ao' && AOW.has(initial)) tail = 'aow'
      sound = (INITIALS[initial] || '') + tail
      // A y- or w- spelling needs the tip for the letters that the reader sees.
      const tip = WRITTEN_TIPS[p.written] || FINAL_TIPS[final] || final
      if (TIPS[tip]) tips.push(tip)
    }
    if (p.r) sound += 'r'
    return {sound, tone, tips: [...new Set(tips)]}
  }

  // A small drawn tone shape. currentColor follows the tone colour.
  const PATHS = {1:'M2 4H18', 2:'M2 15L18 3', 3:'M2 6Q8 18 14 12L18 8', 4:'M2 3L18 15', 0:'M9 9.5h2'}
  function shape(tone) {
    const ns = 'http://www.w3.org/2000/svg'
    const svg = document.createElementNS(ns, 'svg')
    svg.setAttribute('viewBox', '0 0 20 18')
    svg.setAttribute('aria-hidden', 'true')
    svg.classList.add('toneShape')
    const path = document.createElementNS(ns, 'path')
    path.setAttribute('d', PATHS[tone] ?? PATHS[0])
    svg.append(path)
    return svg
  }
  // Words for screen readers and tooltips, for example “foo, goes up”.
  const words = s => s.sound + ', ' + TONES[s.tone].name.toLowerCase()

  return {parse, spell, shape, words, tones: TONES, tips: TIPS}
})()
