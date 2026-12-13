import { useState } from 'react'
import { ApiError, call, callAll } from './api'
import type { MetricOut, MetricPoint, MetricSeriesOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { LineChart } from './chart'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { MetricImport } from './metric-import'
import { Table } from './money'
import { usePages } from './paging'
import { localDay } from './tasks'

// What is not known is said in words everywhere and never shown as zero. A rate always says what it is a rate of.

const grouped = new Intl.NumberFormat('en', { maximumFractionDigits: 6 })
const compact = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 2 })
export const figure = (v: number) => grouped.format(v)
export const many = (n: number, one: string) => `${figure(n)} ${one}${n === 1 ? '' : 's'}`

/** Never rounded to 0% or 100% unless it is. */
function percent(rate: number) {
  const rounded = Math.round(rate * 10_000) / 100
  if (rounded === 0 && rate > 0) return 'under 0.01%'
  if (rounded === 100 && rate < 1) return 'over 99.99%'
  return `${rounded}%`
}

export type Series = Pick<MetricSeriesOut, 'metric' | 'unit' | 'denominator_unit' | 'source'>
type Units = Pick<Series, 'unit' | 'denominator_unit'>
/** Names that differ only in capitals are one series. */
const keyOf = (s: Series) => JSON.stringify([s.metric, s.source, s.unit, s.denominator_unit]).toLowerCase()
const unitText = (s: Units) => (s.denominator_unit ? `${s.unit} out of ${s.denominator_unit}` : s.unit)
export const valueText = (x: MetricPoint, s: Units) => (x.value === null ? 'Not known' : `${figure(x.value)} ${s.unit}`)
export function rateText(x: MetricPoint, s: Units) {
  if (!s.denominator_unit) return '–'
  if (x.denominator === null) return `No rate: number of ${s.denominator_unit} not known`
  const of = `${figure(x.denominator)} ${s.denominator_unit}`
  if (x.rate !== null) return `${percent(x.rate)} of ${of}`
  return x.denominator === 0 ? `No rate: ${of}` : `No rate: value not known, ${of}`
}

interface FormProps extends ProjectPage {
  metric?: MetricOut
  series: MetricSeriesOut[]
  /** A new observation most often continues the series on the screen. */
  like: Series | undefined
  saved: (s: Series) => void
  close: () => void
}

function MetricForm({ project, metric: x, series, like, saved, close }: FormProps) {
  const { ask, notify } = useApp()
  const p = project.id
  const today = localDay()
  const from = x ?? like
  const known = (name: keyof Series) => [...new Set(series.flatMap(s => s[name] ?? []))].map((v): Option => [v, v])
  const fields: Field[] = [
    { name: 'metric', label: 'Metric, such as Wishlist additions', value: from?.metric, options: known('metric') },
    { name: 'source', label: 'Source (where you read it)', value: from?.source, options: known('source') },
    { name: 'observed_date', label: 'Day', value: x?.observed_date ?? today, type: 'date' },
    { name: 'value', label: 'Value, such as 1234.5 (blank if it is not known; 0 only if it was zero)', value: x?.value },
    { name: 'unit', label: 'Unit of the value, such as wishlists', value: from?.unit, options: known('unit') },
    { name: 'denominator', label: 'For a rate: how many it is counted from (blank if not known)', value: x?.denominator },
    {
      name: 'denominator_unit',
      label: 'For a rate: what it is counted from, such as visits',
      value: from?.denominator_unit,
      options: known('denominator_unit'),
    },
    { name: 'notes', label: 'Notes', value: x?.notes, type: 'textarea' },
  ]
  const save = async (v: Entered) => {
    const need = (name: string, what: string) => {
      const found = v.text(name)?.trim()
      if (!found) throw new ApiError(`Enter ${what}.`, 422, undefined, [name])
      return found
    }
    const body = {
      metric: need('metric', 'the name of the metric'),
      source: need('source', 'the source'),
      observed_date: need('observed_date', 'the day'),
      value: v.text('value'),
      unit: need('unit', 'the unit'),
      denominator: v.text('denominator'),
      denominator_unit: v.text('denominator_unit')?.trim() || null,
      notes: v.text('notes'),
    }
    if (x) {
      const path = { p, i: x.id }
      await call('PATCH /api/v1/projects/{p}/metrics/{i}', { path, query: { today }, body: { ...body, revision: x.revision } })
    } else {
      await call('POST /api/v1/projects/{p}/metrics', { path: { p }, query: { today }, body })
    }
    saved(body)
  }
  const archive = async () => {
    if (!x) return
    const name = `${x.metric}, ${x.observed_date}`
    const answer = await ask({
      title: `Archive this observation (${name})?`,
      text: 'Do this for an entry made by mistake. The day can then be recorded again. The observation cannot be brought back in the app yet, and it stays in backups and exports.',
      ok: 'Archive observation',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/metrics/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    notify(`Archived an observation (${name}).`)
  }
  return (
    <FormDialog
      title={x ? 'Edit observation' : 'New observation'}
      fields={fields}
      save={save}
      close={close}
      other={x && { label: 'Archive observation', action: archive }}
    />
  )
}

/** The chart of one series. The table of observations below it has the same numbers. */
function Chart({ project, series: s }: ProjectPage & { series: MetricSeriesOut }) {
  const [wanted, setWanted] = useState<'value' | 'rate'>('value')
  const found = useLoad(
    signal => {
      const { metric, source, unit, denominator_unit } = s
      const query = { metric, source, unit, denominator_unit }
      return call('GET /api/v1/projects/{p}/metric-chart', { path: { p: project.id }, query, signal })
    },
    [project.id],
  )
  const rate = wanted === 'rate' && !!s.denominator_unit
  const points = (found?.points ?? []).map(x => ({
    day: x.observed_date,
    value: rate ? x.rate : x.value,
    text: rate ? rateText(x, s) : valueText(x, s),
  }))
  const gaps = points.filter(x => x.value === null).length
  const large = points.some(x => Math.abs(x.value ?? 0) >= 10_000)
  const format = rate ? percent : large ? (v: number) => compact.format(v) : figure
  const unit = rate ? `${unitText(s)}, in percent` : s.unit
  return (
    <section aria-labelledby="charttitle" className="panel">
      <h2 id="charttitle">{s.metric}</h2>
      <p>
        {unit} <span className="muted">· Source: {s.source}</span>
      </p>
      {s.denominator_unit && (
        <div className="toolbar" role="group" aria-label="What the chart shows">
          <button type="button" aria-pressed={!rate} onClick={() => setWanted('value')}>
            Value
          </button>
          <button type="button" aria-pressed={rate} onClick={() => setWanted('rate')}>
            Rate
          </button>
        </div>
      )}
      {points.length > gaps && (
        <LineChart
          key={wanted}
          label={`Chart of ${s.metric}, ${unit}, from ${points[0]?.day} to ${points.at(-1)?.day}`}
          points={points}
          format={format}
          {...(rate && { top: 1 })}
        />
      )}
      {found && points.length === gaps && <p>There is no {rate ? 'rate' : 'value'} to draw yet.</p>}
      <p className="muted">
        {gaps > 0 && `${rate ? 'Without a rate' : 'Not known'}: ${figure(gaps)} of ${many(points.length, 'observation')}. The line has a gap there. `}
        {found && found.total > points.length && `Only the latest ${figure(points.length)} of ${figure(found.total)} observations are drawn. `}
        All numbers are in the table below.
      </p>
    </section>
  )
}

export function Analytics({ project }: ProjectPage) {
  const [open, setOpen] = useState<{ metric?: MetricOut } | null>(null)
  const [chosen, setChosen] = useState('')
  const path = { p: project.id }
  const series = useLoad(signal => callAll('GET /api/v1/projects/{p}/metric-series', { path, signal }), [project.id])
  const current = series?.find(s => keyOf(s) === chosen) ?? series?.[0]
  const key = current ? keyOf(current) : ''
  const list = usePages<MetricOut>(
    async (cursor, signal) => {
      if (!current) return { items: [], next_cursor: null, total: 0 }
      const { metric, source, unit, denominator_unit } = current
      return call('GET /api/v1/projects/{p}/metrics', { path, query: { metric, source, unit, denominator_unit, cursor }, signal })
    },
    [project.id, key],
  )
  const choose = (s: Series) => setChosen(keyOf(s))
  // The rows of the series before are never shown under the name of the next one.
  const items = list?.items.filter(x => keyOf(x) === key) ?? []
  return (
    <>
      <div className="toolbar">
        <button type="button" onClick={() => setOpen({})}>
          New observation
        </button>
      </div>
      {series?.length === 0 && (
        <p>No observations yet. Record a number you read somewhere, such as the wishlists of one day, or import a CSV file.</p>
      )}
      {!!series?.length && (
        <Table label="Series" head={['Show', 'Metric', 'Latest value', 'Latest rate', 'Observations']}>
          {series.map(s => (
            <tr key={keyOf(s)}>
              <td className="buttons">
                <button
                  type="button"
                  aria-label={`Show: ${s.metric}, ${unitText(s)}, ${s.source}`}
                  aria-pressed={s === current}
                  onClick={() => choose(s)}
                >
                  Show
                </button>
              </td>
              <th scope="row" className="text">
                {s.metric}
                <small>{s.source}</small>
              </th>
              <td className="text">
                {valueText(s.latest, s)}
                <small>{s.latest.observed_date}</small>
              </td>
              <td className="text">{rateText(s.latest, s)}</td>
              <td className="text">
                {figure(s.observations)}
                {s.unknown > 0 && <small>{figure(s.unknown)} not known</small>}
              </td>
            </tr>
          ))}
        </Table>
      )}
      {current && (
        <>
          <Chart key={key} project={project} series={current} />
          <h2>
            Observations: {current.metric}, {current.source}
          </h2>
          <p role="status" className="muted">
            {list && `Showing ${figure(items.length)} of ${figure(list.total)}`}
          </p>
        </>
      )}
      {items.length > 0 && (
        <Table label="Observations" head={['Change', 'Day', 'Value', 'Rate', 'Notes']}>
          {items.map(x => (
            <tr key={x.id}>
              <td className="buttons">
                <button type="button" aria-label={`Edit: ${x.metric}, ${x.observed_date}`} onClick={() => setOpen({ metric: x })}>
                  Edit
                </button>
              </td>
              <th scope="row" className="amount">
                {x.observed_date}
              </th>
              <td className={x.value === null ? 'amount warn' : 'amount'}>{valueText(x, x)}</td>
              <td>{rateText(x, x)}</td>
              <td className="text">{x.notes}</td>
            </tr>
          ))}
        </Table>
      )}
      {list?.more && items.length > 0 && (
        <button type="button" onClick={list.more}>
          Show more ({figure(items.length)} of {figure(list.total)} shown)
        </button>
      )}
      <MetricImport project={project} imported={choose} />
      {open && (
        <MetricForm
          project={project}
          series={series ?? []}
          like={current}
          saved={choose}
          {...(open.metric && { metric: open.metric })}
          close={() => setOpen(null)}
        />
      )}
    </>
  )
}
