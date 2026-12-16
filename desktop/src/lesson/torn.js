// Torn paper edges for buttons, labels and popups.
// Torn.tear(node, options) sets two clip paths on the node in pixels:
// --tear for the outer edge and --tear-in for the same edge moved inwards by
// `rim` pixels. bao.css draws the paper, the paper fibre and the print shadow
// with them. Each node keeps the same edge for the same text, so a redraw
// does not make the edge jump. Without this script the shapes stay rectangles.
window.Torn = (() => {
  const options = new WeakMap()
  const observer = window.ResizeObserver && new ResizeObserver(entries => {
    for (const {target} of entries) draw(target)
  })
  function hash(text) {
    let h = 2166136261
    for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619)
    return h >>> 0
  }
  function random(seed) {
    return () => {
      seed = seed + 0x6d2b79f5 | 0
      let t = Math.imul(seed ^ seed >>> 15, 1 | seed)
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t
      return ((t ^ t >>> 14) >>> 0) / 4294967296
    }
  }
  // The inner points of one edge: positions between 0 and 1 and the depth of
  // the tear at each one. A slow walk gives the long waves, a random term the fibres.
  function edge(length, o, rand) {
    const points = []
    const count = Math.max(2, Math.round(length / o.step))
    let walk = rand() * o.depth
    for (let i = 1; i < count; i++) {
      walk = Math.min(o.depth, Math.max(0, walk + (rand() - .5) * o.depth * .9))
      const fibre = rand() < .18 ? rand() * o.depth * .6 : 0
      points.push([(i + (rand() - .5) * .7) / count, Math.min(o.depth, walk + fibre)])
    }
    return points
  }
  const px = n => Math.round(n * 10) / 10 + 'px'
  function polygon(w, h, o, rims, k) {
    const torn = side => o.edges.includes(side)
    const inset = (side, r) => (torn(side) ? r : 0) + k
    // Each corner is one point that belongs to both of its edges, so no spike sticks out.
    const corner = (x, y, r) => [x === 0 ? inset('l', r) : w - inset('r', r), y === 0 ? inset('t', r) : h - inset('b', r)]
    const [tl, tr, br, bl] = rims.c
    const out = [corner(0, 0, tl)]
    for (const [at, r] of rims.t) out.push([at * w, inset('t', r)])
    out.push(corner(w, 0, tr))
    for (const [at, r] of rims.r) out.push([w - inset('r', r), at * h])
    out.push(corner(w, h, br))
    for (const [at, r] of rims.b) out.push([(1 - at) * w, h - inset('b', r)])
    out.push(corner(0, h, bl))
    for (const [at, r] of rims.l) out.push([inset('l', r), (1 - at) * h])
    return 'polygon(' + out.map(([x, y]) =>
      px(Math.min(w - k, Math.max(k, x))) + ' ' + px(Math.min(h - k, Math.max(k, y)))).join(',') + ')'
  }
  function draw(node) {
    const o = options.get(node)
    if (!o) return
    if (!node.isConnected) { observer?.unobserve(node); return }
    // The paper layers fill the padding box, inside any border.
    const w = node.clientWidth, h = node.clientHeight
    if (!w || !h || (o.w === w && o.h === h)) return
    o.w = w
    o.h = h
    const rand = random(o.seed)
    const rims = {t: edge(w, o, rand), r: edge(h, o, rand), b: edge(w, o, rand), l: edge(h, o, rand),
                  c: [rand(), rand(), rand(), rand()].map(r => r * o.depth * .6)}
    node.style.setProperty('--tear', polygon(w, h, o, rims, 0))
    node.style.setProperty('--tear-in', polygon(w, h, o, rims, o.rim))
  }
  // edges: any of t r b l. depth: the deepest bite in px. step: px between points.
  function tear(node, {edges = 'trbl', depth = 4, step = 9, rim = 2, seed} = {}) {
    options.set(node, {edges, depth, step, rim, seed: seed ?? hash(node.className + '|' + node.textContent)})
    node.classList.add('torn')
    // The first resize notification comes before paint. Avoid forcing a
    // layout for every button while the page is still under construction.
    if (observer) observer.observe(node)
    else draw(node)
    return node
  }
  return {tear}
})()
