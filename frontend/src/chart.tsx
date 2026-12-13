import { type KeyboardEvent, type PointerEvent, useLayoutEffect, useRef, useState } from 'react'

// A line chart of one series by day. It is drawn here: one small chart does not need a library (D-060). Every point is
// also in a table on the page, so nothing can be read from the chart alone.

export interface ChartPoint {
  day: string
  /** null is not known: the line has a gap there, and is never drawn at zero. */
  value: number | null
  /** The whole point in words. */
  text: string
}

const HEIGHT = 260
const PAD = { top: 16, right: 20, bottom: 30, left: 64 }
const MAX_DOTS = 60
const DAY = 86_400_000

/** Round steps of 1, 2 or 5 that cover the values. Zero is always on the axis, so heights can be compared. */
function ticks(values: number[], top: number): number[] {
  const low = Math.min(0, ...values)
  const high = Math.max(0, ...values) || (low < 0 ? 0 : 1)
  const rough = (high - low) / 4
  const size = 10 ** Math.floor(Math.log10(rough))
  const step = ([1, 2, 5, 10].find(n => n * size >= rough * 0.999) ?? 10) * size
  const out: number[] = []
  // Counted in steps: adding 0.1 again and again would drift.
  for (let n = Math.floor(low / step + 1e-9); ; n++) {
    const v = Number((n * step).toPrecision(12))
    if (v > top) break
    out.push(v)
    if (v >= high) break
  }
  return out
}

const at = (day: string) => Date.parse(day + 'T00:00Z')

interface LineChartProps {
  /** What the chart shows, for a screen reader. */
  label: string
  /** The oldest first, with at least one value. */
  points: ChartPoint[]
  format: (v: number) => string
  /** The highest possible value, such as 1 for a rate. */
  top?: number
}

export function LineChart({ label, points, format, top = Infinity }: LineChartProps) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [chosen, setChosen] = useState<number | null>(null)
  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    const measure = () => setWidth(el.clientWidth)
    measure()
    const watch = new ResizeObserver(measure)
    watch.observe(el)
    return () => watch.disconnect()
  }, [])
  const known = points.flatMap(p => (p.value === null ? [] : [p.value]))
  const scale = ticks(known, top)
  const [low = 0, high = 1] = [scale[0], scale.at(-1)]
  const first = at(points[0]?.day ?? '')
  const last = at(points.at(-1)?.day ?? '')
  const right = Math.max(width - PAD.right, PAD.left + 1)
  const bottom = HEIGHT - PAD.bottom
  const across = (time: number) => (last === first ? (PAD.left + right) / 2 : PAD.left + ((time - first) / (last - first)) * (right - PAD.left))
  const x = (day: string) => across(at(day))
  const y = (v: number) => bottom - ((v - low) / (high - low)) * (bottom - PAD.top)

  // A new line starts after each value that is not known.
  const lines: { day: string; value: number }[][] = [[]]
  for (const p of points) {
    if (p.value === null) lines.push([])
    else lines.at(-1)?.push({ day: p.day, value: p.value })
  }
  const drawn = lines.filter(l => l.length)
  const end = drawn.at(-1)?.at(-1)
  const dots = known.length <= MAX_DOTS ? drawn.flat() : [...drawn.flatMap(l => (l.length === 1 ? l : [])), ...(end ? [end] : [])]
  const days = Math.round((last - first) / DAY)
  const marks = Math.min(days, Math.max(1, Math.floor((right - PAD.left) / 130)))
  const dates = Array.from({ length: marks + 1 }, (_, n) => first + (marks ? Math.round((days * n) / marks) : 0) * DAY)
  const anchor = (n: number) => (marks === 0 ? 'middle' : n === 0 ? 'start' : n === marks ? 'end' : 'middle')

  const point = chosen === null ? undefined : points[chosen]
  const nearest = (e: PointerEvent) => {
    const from = e.clientX - (box.current?.getBoundingClientRect().left ?? 0)
    const far = points.map(p => Math.abs(x(p.day) - from))
    setChosen(far.indexOf(Math.min(...far)))
  }
  const step = (e: KeyboardEvent) => {
    const now = chosen ?? points.length - 1
    const next = { ArrowLeft: now - 1, ArrowRight: now + 1, Home: 0, End: points.length - 1 }[e.key]
    if (e.key === 'Escape') setChosen(null)
    if (next === undefined) return
    e.preventDefault()
    setChosen(Math.min(points.length - 1, Math.max(0, next)))
  }
  const here = point ? x(point.day) : 0
  return (
    <div
      ref={box}
      className="chart"
      role="group"
      aria-label={`${label}. Use the left and right arrow keys to read each day.`}
      tabIndex={0}
      onKeyDown={step}
      onFocus={() => setChosen(old => old ?? points.length - 1)}
      onBlur={() => setChosen(null)}
      onPointerMove={nearest}
      onPointerDown={nearest}
      onPointerLeave={() => setChosen(null)}
    >
      {width > 0 && (
        <svg width={width} height={HEIGHT} aria-hidden="true">
          {scale.map(v => (
            <g key={v}>
              <line className={v === 0 ? 'axis' : 'grid'} x1={PAD.left} x2={right} y1={y(v)} y2={y(v)} />
              <text x={PAD.left - 8} y={y(v) + 4} textAnchor="end">
                {format(v)}
              </text>
            </g>
          ))}
          {dates.map((time, n) => (
            <text key={time} x={across(time)} y={HEIGHT - 8} textAnchor={anchor(n)}>
              {new Date(time).toISOString().slice(0, 10)}
            </text>
          ))}
          {points.map(p => p.value === null && <line key={p.day} className="gap" x1={x(p.day)} x2={x(p.day)} y1={bottom - 10} y2={bottom} />)}
          {point && <line className="cross" x1={here} x2={here} y1={PAD.top} y2={bottom} />}
          {drawn.map(l => (
            <polyline key={l[0]?.day} className="line" points={l.map(p => `${x(p.day)},${y(p.value)}`).join(' ')} />
          ))}
          {dots.map((p, n) => (
            <circle key={n} className="dot" cx={x(p.day)} cy={y(p.value)} r={4} />
          ))}
          {point && point.value !== null && <circle className="dot" cx={here} cy={y(point.value)} r={6} />}
        </svg>
      )}
      <div role="status">
        {point && (
          <p className="tip" style={here > width / 2 ? { right: width - here + 10 } : { left: here + 10 }}>
            <strong>{point.text}</strong>
            <small>{point.day}</small>
          </p>
        )}
      </div>
    </div>
  )
}
