const pack = JSON.parse(document.getElementById('payload').textContent)
document.getElementById('payload').remove()
function bytesFor(key,ext) {
  const b64 = pack.audio[key]?.[ext]
  if (!b64) throw new Error('No local audio')
  return Uint8Array.from(atob(b64), c => c.charCodeAt(0))
}
async function invoke(name, args={}) {
  if (name==='theme' || name==='take_request') return null
  if (name==='book') return pack.book
  if (name==='copy') {
    try { await navigator.clipboard.writeText(args.text); return } catch {}
    const box=document.createElement('textarea')
    box.style.cssText='position:fixed;opacity:0;left:0;top:0'
    box.value=args.text; document.body.append(box); box.select()
    const ok=document.execCommand('copy'); box.remove()
    if(!ok) throw new Error('Copy unavailable')
    return
  }
  if (name==='audio') {
    return bytesFor(args.id,args.ext)
  }
  if (name!=='quote') throw new Error('Unsupported request')
  const d = new Date()
  d.setHours(12,0,0,0)
  const offset = Math.max(-3650,Math.min(0,args.offset||0))
  d.setDate(d.getDate()+offset)
  const date = [d.getFullYear(), d.getMonth()+1, d.getDate()].map(x=>String(x).padStart(2,'0')).join('-')
  const {languages,quotes}=pack.quotes
  return {quote:quotes[indexForDay(dayNumber(d),quotes.length)], date, offset,
          languages, lang:languageFor(args.lang||navigator.language,languages)}
}
function listen(name,callback) {
  if(name!=='day-changed') return
  let today=dayNumber()
  const check=()=>{
    if(dayNumber()!==today){today=dayNumber();callback()}
  }
  const midnight=()=>{
    const now=new Date(), next=new Date()
    next.setHours(24,0,1,0)
    setTimeout(()=>{check();midnight()},Math.max(1000,next-now))
  }
  midnight()
  window.addEventListener('focus',check)
  document.addEventListener('visibilitychange',check)
}
