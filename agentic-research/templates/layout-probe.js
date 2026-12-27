// Runs inside the page being checked. Returns measured layout faults; opens nothing and changes nothing.
function layoutProbe(doc, smallest = 10) {
  const win = doc.defaultView
  const root = doc.documentElement
  const found = []
  const seen = new Set()
  const quote = text => { const t = text.replace(/\s+/g, ' ').trim(); return t.length > 60 ? t.slice(0, 57) + '…' : t }
  const add = (level, kind, text, detail) => {
    const key = kind + '|' + text
    if (!seen.has(key)) { seen.add(key); found.push({ level, kind, text, detail }) }
  }
  const parents = function* (el) { for (; el && el.nodeType === 1; el = el.parentElement) yield el }

  // Skip what a reader can't see: hidden, transparent, or cut to a pixel for screen readers.
  const shown = el => {
    if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false
    for (const p of parents(el)) {
      const s = win.getComputedStyle(p)
      if (s.display === 'none') return false // Chrome's checkVisibility misses this for some SVG text
      if (s.clipPath !== 'none' && /inset\((50|100)%/.test(s.clipPath)) return false
      if (s.overflow !== 'visible' && !p.ownerSVGElement && p !== root && p !== doc.body) {
        const r = p.getBoundingClientRect()
        if (r.width <= 2 || r.height <= 2) return false
      }
    }
    return true
  }

  const runs = []
  const walker = doc.createTreeWalker(doc.body, win.NodeFilter.SHOW_TEXT)
  while (walker.nextNode()) {
    const node = walker.currentNode
    const el = node.parentElement
    if (!node.data.trim() || el.closest('script,style,noscript,template,title,option,textarea') || !shown(el)) continue
    const range = doc.createRange()
    range.selectNodeContents(node)
    const rects = [...range.getClientRects()].filter(r => r.width > 1 && r.height > 1)
    if (rects.length) runs.push({ el, text: quote(node.data), rects, style: win.getComputedStyle(el) })
  }

  // A large pale numeral behind a heading is decoration when the page marks it as such. Charts still count.
  const decoration = el => !el.ownerSVGElement && el.closest('[aria-hidden="true"]')

  // The scrolling or clipping box around an element, on the horizontal axis.
  const boxAround = el => {
    for (const p of parents(el.parentElement)) {
      if (p === doc.body || p === root) return null
      if (win.getComputedStyle(p).overflowX !== 'visible' && !p.ownerSVGElement) return p
    }
    return null
  }

  const width = root.clientWidth
  if (root.scrollWidth > width + 1) {
    let widest = null
    for (const el of doc.body.querySelectorAll('*')) {
      if (el.ownerSVGElement || boxAround(el) || !shown(el)) continue
      const right = el.getBoundingClientRect().right
      if (right > width + 1 && (!widest || right >= widest.right)) widest = { el, right }
    }
    const name = widest ? `<${widest.el.tagName.toLowerCase()}> ${quote(widest.el.textContent)}`.trim() : 'the page'
    add('error', 'sideways scroll', name, `${root.scrollWidth - width}px wider than the screen`)
  }

  for (const run of runs) {
    // Text cut off by the box that holds it. A box that scrolls is fine.
    for (const p of parents(run.el)) {
      if (p === doc.body || p === root || p.ownerSVGElement) continue
      const s = win.getComputedStyle(p)
      const box = p.getBoundingClientRect()
      const cutX = /hidden|clip/.test(s.overflowX) && run.rects.some(r => r.right > box.right + 2 || r.left < box.left - 2)
      const cutY = /hidden|clip/.test(s.overflowY) && run.rects.some(r => r.bottom > box.bottom + r.height / 3 || r.top < box.top - r.height / 3)
      if (cutX || cutY) { add('error', 'cut-off text', run.text, `outside <${p.tagName.toLowerCase()}>`); break }
      if (/auto|scroll/.test(s.overflowX + s.overflowY)) break
    }
  }

  // Overlapping text. Glyphs fill less than their line box, so trim it before comparing.
  const boxes = []
  for (const run of runs) if (!decoration(run.el)) for (const r of run.rects) {
    boxes.push({ run, l: r.left + 1, r: r.right - 1, t: r.top + r.height * 0.22, b: r.bottom - r.height * 0.22 })
  }
  boxes.sort((a, b) => a.t - b.t)
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length && boxes[j].t < boxes[i].b; j++) {
    const a = boxes[i], b = boxes[j]
    if (a.run === b.run) continue
    const w = Math.min(a.r, b.r) - Math.max(a.l, b.l), h = Math.min(a.b, b.b) - Math.max(a.t, b.t)
    if (w > 2 && h > 1.5) add('error', 'overlapping text', `${a.run.text} / ${b.run.text}`, `${Math.round(w)}px`)
  }

  // Colours resolve through a canvas pixel, so oklch() and color-mix() work too.
  const pen = Object.assign(doc.createElement('canvas'), { width: 1, height: 1 }).getContext('2d', { willReadFrequently: true })
  const rgba = colour => {
    pen.clearRect(0, 0, 1, 1); pen.fillStyle = '#000'; pen.fillStyle = colour; pen.fillRect(0, 0, 1, 1)
    const [r, g, b, a] = pen.getImageData(0, 0, 1, 1).data
    return [r, g, b, a / 255]
  }
  const over = (top, under) => top.slice(0, 3).map((c, i) => c * top[3] + under[i] * (1 - top[3]))
  const light = c => { const [r, g, b] = c.map(v => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b }
  const contrast = (a, b) => { const [x, y] = [light(a), light(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05) }

  // What is painted behind the middle of a piece of text. null when it is an image or a gradient.
  const behind = (el, r) => {
    const layers = []
    for (const e of doc.elementsFromPoint(r.left + r.width / 2, r.top + r.height / 2)) {
      if (e.closest('text') || /^(line|svg|g)$/.test(e.tagName)) continue // these have a fill colour but paint none
      const s = win.getComputedStyle(e)
      if (/^(img|canvas|video|image)$/i.test(e.tagName) || (!e.ownerSVGElement && s.backgroundImage !== 'none')) return null
      const paint = e.ownerSVGElement ? s.fill : s.backgroundColor
      if (paint === 'none' || /^url/.test(paint)) continue
      const c = rgba(paint)
      c[3] *= +s.opacity * (e.ownerSVGElement ? +s.fillOpacity : 1)
      if (c[3] > 0) layers.push(c)
      if (c[3] >= 0.999) break
    }
    return layers.reverse().reduce((under, top) => over(top, under), [255, 255, 255])
  }

  const small = new Map()
  const blocks = [] // every line of text with its colour, to compare with the pixels behind it
  for (const run of runs) {
    if (decoration(run.el)) continue
    const svg = run.el.ownerSVGElement
    const matrix = svg && run.el.getScreenCTM()
    const px = parseFloat(run.style.fontSize) * (matrix ? Math.hypot(matrix.a, matrix.b) : 1)
    if (px < smallest && !run.el.closest('sup,sub')) {
      const size = px.toFixed(1)
      small.set(size, [...(small.get(size) || []), run.text])
    }
    if (svg && /^(none|url)/.test(run.style.fill)) continue
    const ink = rgba(svg ? run.style.fill : run.style.webkitTextFillColor)
    if (!ink[3]) continue // filled by a gradient or a picture
    for (const p of parents(run.el)) ink[3] *= +win.getComputedStyle(p).opacity
    const large = px >= 24 || (px >= 18.66 && +run.style.fontWeight >= 700)
    const r = run.rects[0]
    const back = behind(run.el, r)
    // Text scrolled out of a box isn't painted where it was measured.
    const box = boxAround(run.el)?.getBoundingClientRect()
    const rects = run.rects.filter(q => q.left >= 0 && q.right <= width + 1 && (!box || (q.left >= box.left - 1 && q.right <= box.right + 1)))
    if (rects.length) blocks.push({ text: run.text, ink, px, large, picture: !back, rects: rects.map(q => [q.left, q.top, q.width, q.height].map(Math.round)) })
    if (!back || r.top < 0 || r.left < 0 || r.left + r.width / 2 > width) continue
    const ratio = contrast(over(ink, back), back)
    if (ratio < (large ? 3 : 4.5)) add('review', 'weak contrast', run.text, `${ratio.toFixed(1)}:1, needs ${large ? 3 : 4.5}:1`)
  }
  for (const [size, texts] of small) add('review', 'tiny text', texts[0], `${size}px, ${texts.length} place${texts.length > 1 ? 's' : ''}`)

  for (const img of doc.images) if (img.complete && !img.naturalWidth && shown(img)) add('error', 'missing image', quote(img.alt || img.getAttribute('src') || 'no source'), 'did not load')
  for (const a of doc.querySelectorAll('a[href^="#"]')) {
    const id = decodeURIComponent(a.getAttribute('href').slice(1))
    if (id && id !== 'top' && !doc.getElementById(id) && !doc.getElementsByName(id).length) add('error', 'dead link', quote(a.textContent) || '#' + id, `nothing is named #${id}`)
  }
  return { found, blocks, texts: runs.length, height: root.scrollHeight }
}

// Settle the rules that depend on the window's height or shape, before the page is measured in a frame as tall as itself.
function settleShape(doc) {
  const visit = rules => {
    for (const rule of rules) {
      if (rule.type === 4 && /height|aspect-ratio|orientation/.test(rule.media.mediaText)) {
        rule.media.mediaText = doc.defaultView.matchMedia(rule.media.mediaText).matches ? 'all' : 'not all'
      }
      if (rule.cssRules) visit(rule.cssRules)
    }
  }
  for (const sheet of doc.styleSheets) try { visit(sheet.cssRules) } catch (e) { /* a style sheet from another site can't be read */ }
}

// Leave everything on the page but the letters, so that a picture shows what is behind them.
function hideLetters(doc) {
  const style = doc.createElement('style')
  style.textContent = `*,*::before,*::after{-webkit-text-fill-color:transparent!important;text-decoration-color:transparent!important;transition:none!important}
    svg text,svg tspan{fill:transparent!important}`
  doc.head.append(style)
}

// Compare each line of text with the pixels behind it. `pictures` show the page without its
// letters. A line is read in pieces about half a letter wide, so a thin wire under a title passes, and a table leg
// that hides two letters of a long line doesn't.
async function readBlocks({ blocks, pictures }) {
  const light = (r, g, b) => { const f = v => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b) }
  const found = [], reported = new Set()
  for (const { from, src } of pictures) {
    const img = await new Promise((yes, no) => { const i = new Image(); i.onload = () => yes(i); i.onerror = no; i.src = src })
    const pen = Object.assign(document.createElement('canvas'), { width: img.width, height: img.height }).getContext('2d', { willReadFrequently: true })
    pen.drawImage(img, 0, 0)
    for (const block of blocks) for (const [left, top, wide, high] of block.rects) {
      // Letters fill the middle of their line box.
      const y = Math.round(top + high * 0.22) - from, h = Math.max(1, Math.round(high * 0.56))
      if (y < 0 || y + h > img.height || left >= img.width) continue
      const w = Math.min(wide, img.width - left), { data } = pen.getImageData(left, y, w, h)
      const need = block.large ? 3 : 4.5, step = Math.max(3, Math.round(block.px / 2)), alpha = block.ink[3]
      const sizes = [], lost = [], weak = []
      for (let row = 0; row < h; row++) for (let x = 0; x < w; x++) {
        const i = (row * w + x) * 4, cell = Math.floor(x / step)
        const back = [data[i], data[i + 1], data[i + 2]]
        const [a, b] = [light(...back), light(...back.map((c, k) => block.ink[k] * alpha + c * (1 - alpha)))]
        const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
        sizes[cell] = (sizes[cell] || 0) + 1
        if (ratio < 1.6) lost[cell] = (lost[cell] || 0) + 1
        if (ratio < need) weak[cell] = (weak[cell] || 0) + 1
      }
      const part = list => sizes.filter((all, k) => (list[k] || 0) > all * 0.35).length / sizes.length
      const say = (level, kind, share, detail) => {
        if (reported.has(kind + block.text)) return
        reported.add(kind + block.text)
        found.push({ level, kind, text: block.text, detail: `${Math.max(1, Math.round(share * 100))}% of a line ${detail}` })
      }
      if (part(lost)) say('error', 'unreadable text', part(lost), 'disappears into what is behind it')
      else if (block.picture && part(weak)) say('review', 'weak contrast over a picture', part(weak), `is below ${need}:1`)
    }
  }
  return { found }
}

// Turn on the page's print rules and return the width in px that its paper leaves between the margins.
function printLayout(doc) {
  const MEDIA_WIDTH = 740
  const papers = { a3: [297, 420], a4: [210, 297], a5: [148, 210], letter: [215.9, 279.4], legal: [215.9, 355.6] }
  const px = { px: 1, mm: 96 / 25.4, cm: 96 / 2.54, in: 96, pt: 96 / 72, pc: 16, em: 16, rem: 16 }
  const size = text => { const m = /^([\d.]+)([a-z]*)$/.exec((text || '').trim()); return m ? m[1] * (px[m[2]] || 0) : null }
  let paper = null, left = null, right = null
  const holds = query => query
    .replace(/\bprint\b/g, 'all')
    .replace(/\((min|max)-width:\s*([^)]+)\)/g, (all, edge, at) => {
      const limit = size(at)
      if (limit === null) return all
      return (edge === 'min' ? MEDIA_WIDTH >= limit : MEDIA_WIDTH <= limit) ? '(min-width: 0px)' : '(max-width: 0px)'
    })
  const visit = rules => {
    for (const rule of rules) {
      if (rule.type === 6 && !rule.selectorText) { // @page
        paper = rule.style.getPropertyValue('size') || paper
        left = size(rule.style.marginLeft) ?? left
        right = size(rule.style.marginRight) ?? right
      }
      if (rule.type === 4) { // @media
        const query = rule.media.mediaText
        rule.media.mediaText = /\bscreen\b/.test(query) && !/\bprint\b/.test(query) ? 'not all' : holds(query)
      }
      if (rule.cssRules) visit(rule.cssRules)
    }
  }
  for (const sheet of doc.styleSheets) {
    const media = sheet.media.mediaText
    if (media) sheet.media.mediaText = /\bscreen\b/.test(media) && !/\bprint\b/.test(media) ? 'not all' : holds(media)
    try { visit(sheet.cssRules) } catch (e) { /* a style sheet from another site can't be read */ }
  }
  const words = (paper || 'a4').toLowerCase().split(/\s+/)
  let [wide, tall] = papers[words.find(w => papers[w])]?.map(mm => mm * px.mm) || words.map(size).filter(Boolean)
  if (!wide) [wide, tall] = papers.a4.map(mm => mm * px.mm)
  if (words.includes('landscape')) wide = tall
  return Math.round(wide - (left ?? 38) - (right ?? 38))
}
