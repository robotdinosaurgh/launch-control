import { Fragment, memo, type ReactNode } from 'react'

// Markdown as React elements (LC-11a, D-049). Text only ever becomes text: there is no HTML string anywhere, so HTML
// in a guide is shown as it was typed. Only http and https addresses become links, and pictures are never loaded.
// What it knows: headings, paragraphs, lists, task lists, quotes, code, tables, lines, emphasis and links. Anything
// else stays visible as typed. The limits below keep the work small for a text made to be slow.

const DEEPEST = 12 // lists in quotes in lists …, and emphasis in emphasis
const LONGEST_LABEL = 1000
const LONGEST_ADDRESS = 2000

/** The address when it may be a link, otherwise null. */
function webAddress(text: string): string | null {
  try {
    const url = new URL(text)
    return url.protocol === 'http:' || url.protocol === 'https:' ? url.href : null
  } catch {
    return null
  }
}

function Link({ to, children }: { to: string; children: ReactNode }) {
  return (
    <a href={to} title={to} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  )
}

const PUNCTUATION = /[!-/:-@[-`{-~]/
const WEB = /^https?:\/\//
const WORD = /[\p{L}\p{N}]/u
const isSpace = (ch: string | undefined) => ch === undefined || /\s/.test(ch)
const isWord = (ch: string | undefined) => ch !== undefined && WORD.test(ch)

/** Where `[label](address "title")` starting at `[` ends, or null when it is not a link. */
function readLink(s: string, at: number): { label: string; address: string; end: number } | null {
  let depth = 0
  let close = -1
  for (let i = at; i < s.length && i - at < LONGEST_LABEL; i++) {
    const ch = s[i]
    if (ch === '\\') i++
    else if (ch === '[') depth++
    else if (ch === ']' && --depth === 0) {
      close = i
      break
    }
  }
  if (close < 0 || s[close + 1] !== '(') return null
  let parens = 0
  for (let i = close + 1; i < s.length && i - close < LONGEST_ADDRESS; i++) {
    if (s[i] === '\n') return null
    if (s[i] === '(') parens++
    else if (s[i] === ')' && --parens === 0) {
      const inside = s.slice(close + 2, i).trim()
      const address = inside.startsWith('<') ? inside.slice(1).split('>')[0] : inside.split(/\s/)[0]
      return { label: s.slice(at + 1, close), address: address ?? '', end: i + 1 }
    }
  }
  return null
}

/** Where the emphasis opened before `from` closes, or -1. */
function closing(s: string, mark: string, from: number): number {
  for (let i = from; i < s.length; i++) {
    if (s[i] === '\\') {
      i++
      continue
    }
    if (!s.startsWith(mark, i)) continue
    if (mark.length === 1 && s[i + 1] === mark) {
      i++ // a double mark inside single emphasis
      continue
    }
    if (i > from && !isSpace(s[i - 1]) && (mark[0] !== '_' || !isWord(s[i + mark.length]))) return i
  }
  return -1
}

const MARKS = ['***', '**', '__', '~~', '*', '_']

function inline(s: string, depth = 0): ReactNode[] {
  const out: ReactNode[] = []
  const unclosed = new Set<string>() // marks known to have no end further on, so the rest is not searched again
  let text = ''
  let i = 0
  const put = (node: ReactNode, end: number) => {
    if (text) out.push(text)
    text = ''
    out.push(<Fragment key={out.length}>{node}</Fragment>)
    i = end
  }
  const nested = (part: string) => (depth < DEEPEST ? inline(part, depth + 1) : part)
  next: while (i < s.length) {
    const ch = s[i] as string
    if (ch === '\\' && s[i + 1] === '\n') {
      put(<br />, i + 2)
      continue
    }
    if (ch === '\\' && PUNCTUATION.test(s[i + 1] ?? '')) {
      text += s[i + 1]
      i += 2
      continue
    }
    if (ch === '\n' && text.endsWith('  ')) {
      text = text.trimEnd()
      put(<br />, i + 1)
      continue
    }
    if (ch === '`') {
      let n = 1
      while (s[i + n] === '`') n++
      const ticks = '`'.repeat(n)
      let end = unclosed.has(ticks) ? -1 : s.indexOf(ticks, i + n)
      while (end >= 0 && s[end + n] === '`') {
        while (s[end] === '`') end++
        end = s.indexOf(ticks, end)
      }
      if (end >= 0) {
        const code = s.slice(i + n, end).replaceAll('\n', ' ')
        put(<code>{code.startsWith(' ') && code.endsWith(' ') && code.trim() ? code.slice(1, -1) : code}</code>, end + n)
        continue
      }
      unclosed.add(ticks)
      text += ticks
      i += n
      continue
    }
    const picture = ch === '!' && s[i + 1] === '['
    if (picture || ch === '[') {
      const found = readLink(s, picture ? i + 1 : i)
      if (found) {
        const to = webAddress(found.address)
        const label = picture ? `Picture: ${found.label || found.address}` : nested(found.label)
        // An address that cannot be opened from here, such as a file name, is shown instead of hidden.
        const address = found.address && ` (${found.address})`
        put(to ? <Link to={to}>{label}</Link> : <>{label}{address}</>, found.end)
        continue
      }
    }
    if (ch === '<') {
      const end = s.slice(i, i + LONGEST_ADDRESS).indexOf('>')
      const address = end > 0 ? s.slice(i + 1, i + end) : ''
      const to = /\s/.test(address) ? null : webAddress(address)
      if (to) {
        put(<Link to={to}>{address}</Link>, i + end + 1)
        continue
      }
    }
    if (ch === 'h' && !isWord(s[i - 1]) && WEB.test(s.slice(i, i + 8))) {
      let end = i
      while (end < s.length && !isSpace(s[end]) && s[end] !== '<' && s[end] !== '>') end++
      while (end > i && '.,;:!?)\'"*_~]|'.includes(s[end - 1] as string)) end--
      const address = s.slice(i, end)
      const to = webAddress(address)
      if (to) {
        put(<Link to={to}>{address}</Link>, end)
        continue
      }
    }
    for (const mark of MARKS) {
      if (!s.startsWith(mark, i)) continue
      const opens = !isSpace(s[i + mark.length]) && (ch !== '_' || !isWord(s[i - 1]))
      if (!opens || unclosed.has(mark)) continue
      const end = closing(s, mark, i + mark.length)
      if (end < 0) {
        unclosed.add(mark)
        continue
      }
      const inner = nested(s.slice(i + mark.length, end))
      put(
        mark === '***' ? (
          <strong>
            <em>{inner}</em>
          </strong>
        ) : mark === '~~' ? (
          <del>{inner}</del>
        ) : mark.length === 2 ? (
          <strong>{inner}</strong>
        ) : (
          <em>{inner}</em>
        ),
        end + mark.length,
      )
      continue next
    }
    text += ch
    i++
  }
  if (text) out.push(text)
  return out
}

const FENCE = /^ {0,3}(`{3,}|~{3,})/
const HEADING = /^ {0,3}(#{1,6})(?:[ \t]|$)/
const RULE = /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/
const QUOTE = /^ {0,3}> ?/
const ITEM = /^( *)([-*+]|\d{1,9}[.)])( +|$)/
const UNDERLINE = /^ {0,3}(=+|-+) *$/
const CODE = /^ {4}/
const blank = (line: string | undefined) => !line?.trim()
const indent = (line: string) => line.length - line.trimStart().length
const startsBlock = (line: string) =>
  FENCE.test(line) || HEADING.test(line) || QUOTE.test(line) || RULE.test(line) || ITEM.test(line)
/** A number in the middle of a paragraph is only a list when it is the first one: "in\n2031. Then" is not. */
const interrupts = (line: string) => startsBlock(line) && !/^ *(?!1[.)])\d+[.)] /.test(line)

/** The cells of a table row. `\|` is a bar in a cell. */
function cells(line: string): string[] {
  const out: string[] = []
  const row = line.trim()
  let cell = ''
  for (let i = row.startsWith('|') ? 1 : 0; i < row.length; i++) {
    if (row[i] === '\\' && row[i + 1] === '|') {
      cell += '|'
      i++
    } else if (row[i] === '|') {
      out.push(cell.trim())
      cell = ''
    } else cell += row[i]
  }
  if (!blank(cell) || !out.length) out.push(cell.trim())
  return out
}
const isTable = (line: string, next: string | undefined) =>
  line.includes('|') &&
  !!next?.includes('-') &&
  cells(next).every(c => /^:?-+:?$/.test(c)) &&
  cells(next).length === cells(line).length

interface Block {
  node: ReactNode
  /** Set for a paragraph: its content without the <p>, for a list item with only one. */
  plain?: ReactNode
}

function blocks(lines: string[], depth: number): Block[] {
  const out: Block[] = []
  const deeper = (inner: string[]): Block[] => {
    if (depth < DEEPEST) return blocks(inner, depth + 1)
    const plain = inner.join('\n')
    return [{ node: <p>{plain}</p>, plain }]
  }
  let i = 0
  while (i < lines.length) {
    const line = lines[i] as string
    if (blank(line)) {
      i++
      continue
    }
    const fence = FENCE.exec(line)?.[1]
    if (fence) {
      const code: string[] = []
      const end = (l: string) => l.trim().startsWith(fence) && !l.trim().replaceAll(fence[0] as string, '')
      for (i++; i < lines.length && !end(lines[i] as string); i++) code.push(lines[i] as string)
      i++
      const by = indent(line)
      out.push({ node: <pre className="code">{code.map(l => l.slice(Math.min(by, indent(l)))).join('\n')}</pre> })
      continue
    }
    const level = HEADING.exec(line)?.[1]?.length
    if (level) {
      let title = line.trim().slice(level).trim()
      let end = title.length
      while (title[end - 1] === '#') end--
      if (isSpace(title[end - 1])) title = title.slice(0, end).trimEnd()
      // The page has the first heading and the resource the second.
      const Tag = `h${Math.min(level + 2, 6)}` as 'h3' | 'h4' | 'h5' | 'h6'
      out.push({ node: <Tag>{inline(title)}</Tag> })
      i++
      continue
    }
    if (RULE.test(line)) {
      out.push({ node: <hr /> })
      i++
      continue
    }
    if (QUOTE.test(line)) {
      const inner: string[] = []
      while (i < lines.length && !blank(lines[i]) && (QUOTE.test(lines[i] as string) || !startsBlock(lines[i] as string))) {
        inner.push((lines[i++] as string).replace(QUOTE, ''))
      }
      out.push({ node: <blockquote>{shown(deeper(inner))}</blockquote> })
      continue
    }
    const item = ITEM.exec(line)
    if (item) {
      const ordered = /\d/.test(item[2] as string)
      const kind = (item[2] as string).at(-1)
      const base = indent(line)
      const entries: Block[][] = []
      const done: (boolean | null)[] = []
      while (i < lines.length) {
        const m = ITEM.exec(lines[i] as string)
        if (!m || (m[2] as string).at(-1) !== kind || indent(lines[i] as string) >= base + 2 || RULE.test(lines[i] as string)) break
        const width = m[0].length // where its text starts
        const inside = Math.min(width, base + 2) // two spaces are enough to belong to the item
        const inner = [(lines[i] as string).slice(m[0].length)]
        for (i++; i < lines.length; i++) {
          const l = lines[i] as string
          if (blank(l)) inner.push('')
          else if (indent(l) >= inside) inner.push(l.slice(Math.min(width, indent(l))))
          else if (!blank(lines[i - 1]) && !startsBlock(l)) inner.push(l.trimStart())
          else break
        }
        const task = /^\[([ xX])\] /.exec(inner[0] as string)
        done.push(task ? task[1] !== ' ' : null)
        if (task) inner[0] = (inner[0] as string).slice(4)
        entries.push(deeper(inner))
      }
      const rows = entries.map((e, n) => (
        <li key={n} className={done[n] === null ? undefined : 'todo'}>
          {done[n] !== null && <span role="img" aria-label={done[n] ? 'Done' : 'Not done'}>{done[n] ? '☑' : '☐'} </span>}
          {shown(e, e.filter(b => b.plain !== undefined).length < 2)}
        </li>
      ))
      const start = Number.parseInt(item[2] as string, 10)
      out.push({ node: ordered ? <ol start={start}>{rows}</ol> : <ul>{rows}</ul> })
      continue
    }
    if (isTable(line, lines[i + 1])) {
      const head = cells(line)
      const body: string[][] = []
      for (i += 2; i < lines.length && !blank(lines[i]) && (lines[i] as string).includes('|'); i++) body.push(cells(lines[i] as string))
      out.push({
        node: (
          <div className="scroll" role="region" aria-label="Table" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  {head.map((c, n) => (
                    <th key={n} scope="col">
                      {inline(c)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {body.map((r, n) => (
                  <tr key={n}>
                    {/* A cell too many stays visible. */}
                    {Array.from({ length: Math.max(head.length, r.length) }, (_, k) => (
                      <td key={k}>{inline(r[k] ?? '')}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ),
      })
      continue
    }
    if (CODE.test(line)) {
      const code: string[] = []
      while (i < lines.length && (CODE.test(lines[i] as string) || blank(lines[i]))) code.push((lines[i++] as string).slice(4))
      out.push({ node: <pre className="code">{code.join('\n').trimEnd()}</pre> })
      continue
    }
    const para = [line.trimStart()]
    let title = 0
    for (i++; i < lines.length && !blank(lines[i]); i++) {
      const under = UNDERLINE.exec(lines[i] as string)?.[1]
      if (under) {
        title = under[0] === '=' ? 3 : 4
        i++
        break
      }
      if (interrupts(lines[i] as string) || isTable(lines[i] as string, lines[i + 1])) break
      para.push((lines[i] as string).trimStart())
    }
    const plain = inline(para.join('\n').trimEnd())
    out.push(title ? { node: title === 3 ? <h3>{plain}</h3> : <h4>{plain}</h4> } : { node: <p>{plain}</p>, plain })
  }
  return out
}

const shown = (all: Block[], tight = false) =>
  all.map((b, n) => <Fragment key={n}>{tight && b.plain !== undefined ? b.plain : b.node}</Fragment>)

/** Memoised: the same text is not read again when something else on the page changes. */
export const Markdown = memo(function Markdown({ text }: { text: string }) {
  const lines = text.split(/\r\n|\r|\n/).map(l => l.replace(/^[ \t]+/, lead => lead.replaceAll('\t', '    ')))
  return <div className="markdown">{shown(blocks(lines, 0))}</div>
})
