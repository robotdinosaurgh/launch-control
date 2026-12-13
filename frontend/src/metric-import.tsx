import { useEffect, useRef, useState } from 'react'
import { ApiError, call, messageOf, toBase64 } from './api'
import type { CsvLine, MetricColumns, MetricImportPreviewOut } from './api-types'
import { figure, many, rateText, type Series, valueText } from './analytics'
import { type ProjectPage, useApp } from './app-context'
import { Table } from './money'
import { localDay } from './tasks'

interface Source {
  name: keyof MetricColumns
  label: string
  optional?: boolean
  /** It can also be one text for every row. */
  text?: boolean
}
const FIELDS: readonly Source[] = [
  { name: 'observed_date', label: 'Day' },
  { name: 'value', label: 'Value' },
  { name: 'metric', label: 'Metric', text: true },
  { name: 'unit', label: 'Unit', text: true },
  { name: 'source', label: 'Source', text: true },
  { name: 'denominator', label: 'Counted from: how many', optional: true },
  { name: 'denominator_unit', label: 'Counted from: what', optional: true, text: true },
  { name: 'notes', label: 'Notes', optional: true },
]
const LISTED = 100
const SAME = '\n' // no heading is this: they are trimmed

function Lines({ label, lines }: { label: string; lines: CsvLine[] }) {
  const [all, setAll] = useState(false)
  return (
    <>
      <Table label={label} head={['Line', 'Why', 'Row']}>
        {(all ? lines : lines.slice(0, LISTED)).map(x => (
          <tr key={x.line}>
            <th scope="row">{x.line}</th>
            <td className="text">{x.reason}</td>
            <td className="text">{x.text}</td>
          </tr>
        ))}
      </Table>
      {!all && lines.length > LISTED && (
        <button type="button" onClick={() => setAll(true)}>
          Show all {figure(lines.length)}
        </button>
      )}
    </>
  )
}

/** What the check found, and the button that imports exactly that. */
function Checked({ r, commit }: { r: MetricImportPreviewOut; commit: () => void }) {
  return (
    <>
      {r.rejected.length > 0 && (
        <>
          <h3>Rejected rows</h3>
          <Lines label="Rejected rows" lines={r.rejected} />
        </>
      )}
      {r.duplicates.length > 0 && (
        <details>
          <summary>Already there ({figure(r.duplicates.length)})</summary>
          <Lines label="Rows that are already there" lines={r.duplicates} />
        </details>
      )}
      {r.new === 0 && <p>There is nothing new to import.</p>}
      {r.new > 0 && (
        <>
          <h3>New observations{r.new > r.sample.length && `: the first ${r.sample.length} of ${figure(r.new)}`}</h3>
          <Table label="New observations" head={['Line', 'Day', 'Metric', 'Value', 'Rate']}>
            {r.sample.map(x => (
              <tr key={x.line}>
                <th scope="row">{x.line}</th>
                <td className="amount">{x.observed_date}</td>
                <td className="text">
                  {x.metric}
                  <small>{x.source}</small>
                </td>
                <td className={x.value === null ? 'amount warn' : 'amount'}>{valueText(x, x)}</td>
                <td>{rateText(x, x)}</td>
              </tr>
            ))}
          </Table>
          <div className="toolbar">
            <button type="button" onClick={commit}>
              Import {many(r.new, 'observation')}
              {r.rejected.length > 0 && ` and leave out ${many(r.rejected.length, 'rejected row')}`}
            </button>
          </div>
        </>
      )}
    </>
  )
}

/** Nothing is imported before the user has seen what happens to each row, and then exactly that. */
export function MetricImport({ project, imported }: ProjectPage & { imported: (s: Series) => void }) {
  const { notify, reload } = useApp()
  const path = { p: project.id }
  const [file, setFile] = useState<{ name: string; content: string } | null>(null)
  const [from, setFrom] = useState<Record<string, string>>({}) // a heading, SAME, or '' for none
  const [texts, setTexts] = useState<Record<string, string>>({})
  const [found, setFound] = useState<{ asked: string; result: MetricImportPreviewOut } | null>(null)
  const [error, setError] = useState<{ message: string; fields: string[] } | null>(null)
  const [busy, setBusy] = useState(false)
  const form = useRef<HTMLFormElement>(null)
  const asked = JSON.stringify([from, texts])
  // A check is shown only while it answers what is on the screen.
  const result = found?.asked === asked && found.result.digest ? found.result : null
  useEffect(() => {
    if (error) form.current?.querySelector<HTMLElement>('[aria-invalid]')?.focus()
  }, [error])

  const act = async (action: () => Promise<void>) => {
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (e) {
      setError({ message: messageOf(e), fields: e instanceof ApiError ? e.fields : [] })
    } finally {
      setBusy(false)
    }
  }
  const look = (body: { content: string; columns?: MetricColumns; texts?: Record<string, string> }) =>
    call('POST /api/v1/projects/{p}/metric-import/preview', { path, query: { today: localDay() }, body })
  const show = (shownFor: string, r: MetricImportPreviewOut) => {
    setFound({ asked: shownFor, result: r })
    const names = FIELDS.filter(f => r.missing.includes(f.name)).map(f => f.label)
    if (names.length) setError({ message: `Say where these come from: ${names.join(', ')}`, fields: r.missing })
  }
  const clear = () => {
    setFile(null)
    setFound(null)
    setError(null)
  }
  const choose = (chosen: File) =>
    act(async () => {
      clear()
      if (chosen.size > 1_000_000) throw new Error(`“${chosen.name}” is too large (at most 1 MB).`)
      const content = await toBase64(chosen)
      const r = await look({ content })
      // What the file does not have is most often the same for every row.
      const start = Object.fromEntries(FIELDS.map(f => [f.name, r.columns[f.name] ?? (f.text && !f.optional ? SAME : '')]))
      setFile({ name: chosen.name, content })
      setFrom(start)
      setTexts({})
      show(JSON.stringify([start, {}]), r)
    })
  const body = () => ({
    content: file?.content ?? '',
    columns: Object.fromEntries(FIELDS.map(f => [f.name, from[f.name] !== SAME && from[f.name] ? from[f.name] : null])) as MetricColumns,
    texts: Object.fromEntries(FIELDS.flatMap(f => (from[f.name] === SAME && texts[f.name]?.trim() ? [[f.name, texts[f.name] ?? '']] : []))),
  })
  const check = () => act(async () => show(asked, await look(body())))
  const commit = (r: MetricImportPreviewOut) =>
    act(async () => {
      const done = await call('POST /api/v1/projects/{p}/metric-import/commit', {
        path,
        query: { today: localDay() },
        body: { ...body(), digest: r.digest ?? '', leave_out_rejected: r.rejected.length > 0 },
      })
      const rest = [done.duplicates && `${done.duplicates} already there`, done.left_out && `${done.left_out} rejected and left out`]
      const others = rest.filter(Boolean).join(', ')
      notify(`Imported ${many(done.imported, 'observation')}${others && ` (${others})`}. Backup before the import: ${done.backup}.`)
      if (r.sample[0]) imported(r.sample[0])
      clear()
      await reload()
    })
  const invalid = (name: string) => error?.fields.includes(name) || undefined
  const counts = (r: MetricImportPreviewOut) =>
    [
      `${figure(r.new)} new${r.unknown ? ` (${figure(r.unknown)} without a value)` : ''}`,
      `${figure(r.duplicates.length)} already there`,
      `${figure(r.rejected.length)} rejected`,
    ].join(', ')
  return (
    <section aria-labelledby="importtitle" className="panel">
      <h2 id="importtitle">Import a CSV file</h2>
      <p className="muted">
        Each row is one observation, with the day as 2031-04-30 and plain numbers such as 1234.5. A blank value is recorded as
        not known. First you see what happens to each row. What is already recorded is never replaced.
      </p>
      <label>
        CSV file, at most 1 MB and 5,000 rows
        <input
          type="file"
          accept=".csv,.tsv,.txt,text/csv"
          onChange={e => {
            const chosen = e.target.files?.[0]
            e.target.value = '' // the same file can be chosen again after it was corrected
            if (chosen) void choose(chosen)
          }}
        />
      </label>
      {file && (
        <form
          ref={form}
          aria-label="Columns"
          onSubmit={e => {
            e.preventDefault()
            void check()
          }}
        >
          <h3>Columns of “{file.name}”</h3>
          <div className="columns">
            {FIELDS.map(f => (
              <div key={f.name}>
                <label>
                  {f.label}
                  <select
                    name={f.name}
                    value={from[f.name]}
                    aria-invalid={from[f.name] === SAME ? undefined : invalid(f.name)}
                    onChange={e => setFrom({ ...from, [f.name]: e.target.value })}
                  >
                    {f.optional && <option value="">Not in the file</option>}
                    {!f.optional && !f.text && <option value="">Choose a column</option>}
                    {f.text && <option value={SAME}>The same for every row</option>}
                    {found?.result.headings.map(h => (
                      <option key={h} value={h}>
                        Column “{h}”
                      </option>
                    ))}
                  </select>
                </label>
                {from[f.name] === SAME && (
                  <input
                    name={`${f.name}_text`}
                    aria-label={`${f.label} for every row`}
                    maxLength={200}
                    value={texts[f.name] ?? ''}
                    aria-invalid={invalid(f.name)}
                    onChange={e => setTexts({ ...texts, [f.name]: e.target.value })}
                  />
                )}
              </div>
            ))}
          </div>
          <div className="toolbar">
            <button>Check file</button>
            <button type="button" onClick={clear}>
              Cancel import
            </button>
          </div>
        </form>
      )}
      <p className="warn" role="alert">
        {error?.message}
      </p>
      <p role="status">{busy ? 'Working…' : result && `${many(result.rows, 'row')}: ${counts(result)}. Nothing is imported yet.`}</p>
      {result && <Checked r={result} commit={() => void commit(result)} />}
    </section>
  )
}
