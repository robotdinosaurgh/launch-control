// Run in the page by test_accessibility.py: every problem found in the open dialog, or else in the whole page, as text.
// The limits are those of WCAG 2.2 AA. It sees what can be measured; it does not replace trying a screen reader.
() => {
  const out = []
  const root = [...document.querySelectorAll('dialog[open]')].at(-1) ?? document.body
  const say = e => `${e.tagName.toLowerCase()}${e.id && '#' + e.id}${e.getAttribute('name') ? `[name=${e.getAttribute('name')}]` : ''} "${(e.innerText ?? e.textContent ?? '').trim().replace(/\s+/g, ' ').slice(0, 50)}"`
  const add = (rule, e, more = '') => out.push(`${rule}: ${say(e)} ${more}`.trim())
  const seen = e => e.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && e.getClientRects().length > 0
  const all = selector => [...root.querySelectorAll(selector)].filter(seen)

  // Colours, drawn on a canvas so that the browser reads every way to write one.
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 1
  const pen = canvas.getContext('2d', { willReadFrequently: true })
  const rgba = colour => {
    pen.clearRect(0, 0, 1, 1)
    pen.fillStyle = colour
    pen.fillRect(0, 0, 1, 1)
    const [r, g, b, a] = pen.getImageData(0, 0, 1, 1).data
    return [r, g, b, a / 255]
  }
  const over = (top, under) => [0, 1, 2].map(i => top[i] * top[3] + under[i] * (1 - top[3])).concat(1)
  const behind = e => {
    const layers = [rgba(getComputedStyle(document.documentElement).backgroundColor)]
    const own = []
    for (let x = e; x; x = x.parentElement) own.push(rgba(getComputedStyle(x).backgroundColor))
    return own.reverse().reduce((under, top) => over(top, under), layers[0])
  }
  const light = colour => {
    const [r, g, b] = colour.map(v => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const contrast = (colour, under) => {
    const [low, high] = [light(over(rgba(colour), under)), light(under)].sort((a, b) => a - b)
    return (high + 0.05) / (low + 0.05)
  }

  const texts = new Set()
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
  while (walk.nextNode()) if (walk.currentNode.data.trim()) texts.add(walk.currentNode.parentElement)
  for (const e of texts) {
    if (!seen(e) || ['SCRIPT', 'STYLE', 'OPTION'].includes(e.tagName) || e.closest('[disabled],[aria-disabled=true]')) continue
    const s = getComputedStyle(e)
    const size = parseFloat(s.fontSize)
    const found = contrast(e.closest('svg') ? s.fill : s.color, behind(e))
    if (found < (size >= 24 || (size >= 18.66 && s.fontWeight >= 700) ? 3 : 4.5)) add('text contrast', e, found.toFixed(2))
  }
  for (const e of all('input:not([type=checkbox],[type=radio],[type=hidden]),select,textarea')) {
    const s = getComputedStyle(e)
    const [own, around] = [behind(e), behind(e.parentElement)]
    if (contrast(s.color, own) < 4.5) add('text contrast', e, 'of the value')
    if (e.placeholder && contrast(getComputedStyle(e, '::placeholder').color, own) < 4.5) add('text contrast', e, 'of the placeholder')
    if (contrast(s.borderTopColor, around) < 3) add('field edge', e, contrast(s.borderTopColor, around).toFixed(2))
  }

  // What a screen reader calls each control.
  const spoken = e =>
    [...e.childNodes].map(n => (n.nodeType === 3 ? n.data : n.nodeType !== 1 || n.ariaHidden === 'true' ? '' : (n.ariaLabel ?? spoken(n)))).join('').trim()
  const byId = ids => (ids ?? '').split(/\s+/).filter(Boolean).map(id => document.getElementById(id)?.textContent ?? '').join(' ').trim()
  const isField = e => ['INPUT', 'SELECT', 'TEXTAREA'].includes(e.tagName)
  const name = e =>
    byId(e.getAttribute('aria-labelledby')) || e.ariaLabel?.trim() || [...(e.labels ?? [])].map(spoken).join(' ').trim() || (isField(e) ? '' : spoken(e)) || e.title
  const controls = all('a[href],button,input:not([type=hidden]),select,textarea,summary,[tabindex="0"],[role=button],[role=region]')
  const named = {}
  for (const e of controls) {
    const called = name(e)
    if (!called) add('no name', e)
    if (e.tagName !== 'BUTTON') continue
    ;(named[called] ??= []).push(e)
    // Speech input needs the words on the button in its name.
    if (!called.toLowerCase().includes((e.innerText ?? '').trim().toLowerCase())) add('name without its text', e, called)
  }
  for (const [called, same] of Object.entries(named)) if (same.length > 1) add('same name', same[0], `"${called}" x${same.length}`)

  const ids = [...document.querySelectorAll('[id]')].map(e => e.id)
  for (const id of new Set(ids.filter((x, n) => ids.indexOf(x) !== n))) out.push('duplicate id: ' + id)
  for (const a of ['aria-describedby', 'aria-labelledby', 'aria-controls']) {
    for (const e of all(`[${a}]`)) for (const id of e.getAttribute(a).split(/\s+/)) if (!document.getElementById(id)) add('broken ' + a, e, id)
  }
  const headings = all('h1,h2,h3,h4,h5,h6')
  const tops = headings.filter(h => h.tagName === 'H1').length
  if (root === document.body && tops !== 1) out.push(`main heading: ${tops}`)
  let level = root === document.body ? 0 : 1
  for (const h of headings) {
    if (Number(h.tagName[1]) > level + 1) add('heading level skipped', h, `h${level} to ${h.tagName.toLowerCase()}`)
    level = Number(h.tagName[1])
  }
  for (const t of all('table')) {
    if (!t.querySelector('th')) add('table without headings', t)
    if (!t.caption && !t.ariaLabel && !t.closest('[role=region][aria-label],#calendar')) add('table without a name', t)
  }

  // At least 24 by 24 pixels to hit, the label of a field included. A link inside a sentence may be lower.
  for (const e of all('button,input:not([type=hidden]),select,summary')) {
    const boxes = [e, ...(e.labels ?? [])].map(x => x.getBoundingClientRect())
    if (!boxes.some(b => b.width >= 24 && b.height >= 24)) add('small target', e, `${Math.round(boxes[0].width)}x${Math.round(boxes[0].height)}`)
  }

  const page = document.documentElement
  if (page.scrollWidth > innerWidth) out.push(`page scrolls sideways: ${page.scrollWidth} > ${innerWidth}`)
  if (root !== document.body) {
    const box = root.getBoundingClientRect()
    if (root.scrollWidth > root.clientWidth + 1) add('dialog scrolls sideways', root)
    if (box.top < 0 || box.left < 0 || box.bottom > innerHeight || box.right > innerWidth) add('dialog outside the window', root)
  }
  return out
}
