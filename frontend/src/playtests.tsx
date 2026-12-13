import { useEffect, useRef, useState } from 'react'
import { ApiError, call, callAll, messageOf, saveText } from './api'
import type { PlaytestOut, PlaytestReportOut, PlaytestSummaryOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { SEVERITIES, STATUSES } from './issues'
import { Table } from './money'
import { usePages } from './paging'
import { localDay } from './tasks'
import { useSettled } from './tasks-page'

// What was observed and what the tester reported are kept apart everywhere: in the form, the list and the report.

const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`
/** Long notes are read in full in the form. */
const short = (text: string | null) => (text && text.length > 200 ? text.slice(0, 200).trimEnd() + '…' : text)
const nameOf = (x: PlaytestOut) => (x.session_date ? `${x.tester_code}, ${x.session_date}` : 'planned session')

function PlaytestForm({ project, playtest: x, builds, close }: ProjectPage & { playtest?: PlaytestOut; builds: string[]; close: () => void }) {
  const { ask, notify } = useApp()
  const p = project.id
  const today = localDay()
  // The issues may arrive after the form opens; until then the form offers the links the session already has.
  const issues = useLoad(signal => callAll('GET /api/v1/projects/{p}/issues', { path: { p }, signal }), [p])
  const fields: Field[] = [
    { name: 'session_date', label: 'Day of the session (blank while it is planned)', value: x?.session_date, type: 'date' },
    { name: 'build', label: 'Build', value: x?.build, options: builds.map((b): Option => [b, b]) },
    { name: 'tester_code', label: 'Tester code, such as T-07 (not a name; the same code each time for the same person)', value: x?.tester_code },
    {
      name: 'consent_note',
      label: 'Consent (what the tester agreed to, and when; without it the session is not in the report)',
      value: x?.consent_note,
      type: 'textarea',
    },
    { name: 'hypothesis', label: 'What you want to find out (write it before the session)', value: x?.hypothesis, type: 'textarea' },
    { name: 'observed', label: 'Observed: what you saw the tester do', value: x?.observed, type: 'textarea' },
    { name: 'duration_minutes', label: 'Observed: minutes played', value: x?.duration_minutes, type: 'number' },
    {
      name: 'replay',
      label: 'Observed: played again without being asked',
      value: x?.replay == null ? '' : x.replay ? 'yes' : 'no',
      type: 'select',
      options: [
        ['', 'Not noted'],
        ['yes', 'Yes'],
        ['no', 'No'],
      ],
    },
    { name: 'reported', label: 'Reported: what the tester said', value: x?.reported, type: 'textarea' },
    {
      name: 'rating',
      label: 'Reported: rating the tester gave',
      value: x?.rating,
      type: 'select',
      options: [['', 'Not asked'], ['5', '5 (best)'], ['4', '4'], ['3', '3'], ['2', '2'], ['1', '1 (worst)']],
    },
    {
      name: 'issue_ids',
      label: 'Issues seen in this session',
      value: x?.issues.map(i => i.id) ?? [],
      type: 'multi',
      options: (issues ?? x?.issues ?? []).map((i): Option => [i.id, `${i.title} (${SEVERITIES[i.severity]}, ${STATUSES[i.status]})`]),
    },
  ]
  const save = async (v: Entered) => {
    const replay = v.text('replay')
    const body = {
      session_date: v.text('session_date'),
      build: v.text('build'),
      tester_code: v.text('tester_code'),
      consent_note: v.text('consent_note'),
      hypothesis: v.text('hypothesis'),
      observed: v.text('observed'),
      duration_minutes: v.number('duration_minutes'),
      replay: replay === null ? null : replay === 'yes',
      reported: v.text('reported'),
      rating: v.number('rating'),
      issue_ids: v.list('issue_ids'),
    }
    if (x) {
      const path = { p, i: x.id }
      await call('PATCH /api/v1/projects/{p}/playtests/{i}', { path, query: { today }, body: { ...body, revision: x.revision } })
    } else {
      await call('POST /api/v1/projects/{p}/playtests', { path: { p }, query: { today }, body })
    }
  }
  const archive = async () => {
    if (!x) return
    const answer = await ask({
      title: `Archive this session (${nameOf(x)})?`,
      text: 'Do this for an entry made by mistake. The session is no longer counted or reported. It cannot be brought back in the app yet, and it stays in backups and exports.\n\nIf a tester takes back their consent, clear the texts of the session first.',
      ok: 'Archive session',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/playtests/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    notify(`Archived a session (${nameOf(x)}).`)
  }
  return (
    <FormDialog
      title={x ? 'Edit session' : 'New session'}
      fields={fields}
      save={save}
      close={close}
      other={x && { label: 'Archive session', action: archive }}
    />
  )
}

/** Every figure says how many sessions it is based on. */
function Sample({ s, build }: { s: PlaytestSummaryOut; build: string }) {
  const given = s.ratings.flatMap((n, i) => (n ? `${i + 1} from ${many(n, 'session')}` : []))
  return (
    <section aria-labelledby="sampletitle" className="panel">
      <h2 id="sampletitle">Sample: {build ? `build ${build}` : 'all builds'}</h2>
      <p>
        <strong>
          {many(s.sessions, 'session')} with {many(s.testers, 'tester')}
        </strong>
        . <span className="muted">These are the people you asked to play, so this does not show how common something is among all players.</span>
      </p>
      {s.sessions > 0 && (
        <dl>
          <dt>Observed: time played</dt>
          <dd>{s.timed ? `${many(s.minutes, 'minute')}, noted in ${s.timed} of ${s.sessions} sessions` : 'Not noted'}</dd>
          <dt>Observed: played again without being asked</dt>
          <dd>{s.replay_noted ? `${s.replayed} of ${s.replay_noted}, noted in ${s.replay_noted} of ${s.sessions} sessions` : 'Not noted'}</dd>
          <dt>Reported: rating from 1 to 5</dt>
          <dd>{s.rated ? `${given.join(', ')}, noted in ${s.rated} of ${s.sessions} sessions` : 'Not asked'}</dd>
        </dl>
      )}
    </section>
  )
}

/** The text is made by the server, shown in full, and saved exactly as shown. */
function Report({ project, build, summary }: ProjectPage & { build: string; summary: PlaytestSummaryOut }) {
  const { notify, run } = useApp()
  const [words, setWords] = useState('')
  const [error, setError] = useState<{ message: string; fields: string[] } | null>(null)
  // A report is shown only while it answers what is on the screen: not after the words or the sessions changed.
  const [found, setFound] = useState<{ asked: string; from: PlaytestSummaryOut; result: PlaytestReportOut } | null>(null)
  const field = useRef<HTMLTextAreaElement>(null)
  const asked = JSON.stringify([words, build])
  const latest = useRef(asked)
  latest.current = asked
  const result = found && found.asked === asked && found.from === summary ? found.result : null
  useEffect(() => {
    if (error?.fields.length) field.current?.focus()
  }, [error])
  const make = async () => {
    setError(null)
    try {
      const body = { build: build || null, remove: words.split('\n').flatMap(w => w.trim() || []) }
      const answer = await call('POST /api/v1/projects/{p}/playtest-report', { path: { p: project.id }, body })
      setFound({ asked, from: summary, result: answer })
    } catch (e) {
      if (latest.current === asked) setError({ message: messageOf(e), fields: e instanceof ApiError ? e.fields : [] })
    }
  }
  return (
    <section aria-labelledby="reporttitle" className="panel">
      <h2 id="reporttitle">Redacted report: {build ? `build ${build}` : 'all builds'}</h2>
      <p className="muted">
        A text you can share. It leaves out tester codes, consent notes, exact days, email and web addresses, names that start
        with @, phone numbers that start with +, and user folders. Sessions without a consent note are not in it. Nothing is
        stored or sent.
      </p>
      <form
        onSubmit={e => {
          e.preventDefault()
          void make()
        }}
      >
        <label>
          Names and other words to remove (one per line)
          <textarea
            ref={field}
            name="remove"
            value={words}
            aria-invalid={!!error?.fields.length || undefined}
            onChange={e => setWords(e.target.value)}
          />
        </label>
        <p className="warn" role="alert">
          {error?.message}
        </p>
        <div className="toolbar">
          <button>Make report</button>
        </div>
      </form>
      <div role="status">
        {result && (
          <>
            <p className="warn">
              Read the whole report before you share it. Launch Control cannot recognize a name: add each one above and make the
              report again.
            </p>
            <p>
              {many(result.sessions, 'session')} with {many(result.testers, 'tester')}. {many(result.removed, 'passage')} removed.
              {result.left_out > 0 && ` Left out: ${many(result.left_out, 'session')} without a consent note.`}
            </p>
            {result.not_found.length > 0 && (
              <p className="warn">Not found, perhaps spelled differently: {result.not_found.join(', ')}.</p>
            )}
          </>
        )}
      </div>
      {result && (
        <>
          <div className="preview" role="region" aria-label="Report" tabIndex={0}>
            <pre>{result.text}</pre>
          </div>
          <div className="toolbar">
            <button
              type="button"
              onClick={() => run(async () => notify(`Report saved as ${await saveText(result.text, result.filename)} (in your downloads folder).`))}
            >
              Save report
            </button>
          </div>
        </>
      )}
    </section>
  )
}

type Filter = '' | 'held' | 'planned' | 'no_consent'
const only = (filter: Filter) => {
  if (filter === 'held') return { planned: false }
  if (filter === 'planned') return { planned: true }
  if (filter === 'no_consent') return { planned: false, consent: false }
  return {}
}

export function Playtests({ project }: ProjectPage) {
  const [open, setOpen] = useState<{ playtest?: PlaytestOut } | null>(null)
  const [search, setSearch] = useState('')
  const [build, setBuild] = useState('')
  const [filter, setFilter] = useState<Filter>('')
  const q = useSettled(search)
  const path = { p: project.id }
  // With its build, so that the figures of one build are never shown under the name of another.
  const sample = useLoad(
    async signal => ({
      build,
      s: await call('GET /api/v1/projects/{p}/playtest-summary', { path, query: { build: build || undefined }, signal }),
    }),
    [project.id, build],
  )
  const list = usePages<PlaytestOut>(
    (cursor, signal) => {
      const query = { q: q || undefined, build: build || undefined, ...only(filter), cursor }
      return call('GET /api/v1/projects/{p}/playtests', { path, query, signal })
    },
    [project.id, q, build, filter],
  )
  const builds = sample?.s.builds ?? []
  const filtered = !!(q || build || filter)
  return (
    <>
      <div className="toolbar">
        <button type="button" onClick={() => setOpen({})}>
          New session
        </button>
        <input
          type="search"
          placeholder="Search sessions"
          aria-label="Search sessions"
          maxLength={200}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select aria-label="Filter by build" value={build} onChange={e => setBuild(e.target.value)}>
          <option value="">All builds</option>
          {/* The chosen build stays in the list, even when its last session was changed or archived. */}
          {(build && !builds.includes(build) ? [build, ...builds] : builds).map(b => (
            <option key={b} value={b}>
              Build {b}
            </option>
          ))}
        </select>
        <select aria-label="Filter sessions" value={filter} onChange={e => setFilter(e.target.value as Filter)}>
          <option value="">All sessions</option>
          <option value="held">Took place</option>
          <option value="planned">Planned</option>
          <option value="no_consent">No consent note</option>
        </select>
      </div>
      {sample && sample.build === build && (builds.length > 0 || sample.s.sessions > 0) && <Sample s={sample.s} build={build} />}
      {!!sample?.s.without_consent && sample.build === build && (
        <p className="warn">Sessions without a consent note: {sample.s.without_consent}. They are not in the report.</p>
      )}
      <p role="status" className="muted">
        {list && `Showing ${list.items.length} of ${list.total}${filtered ? ' (filtered)' : ''}`}
      </p>
      {list?.total === 0 && !filtered && (
        <p>No sessions yet. Plan one with what you want to find out, or record one that took place: one entry for each tester.</p>
      )}
      {list && list.items.length > 0 && (
        <Table label="Playtest sessions" head={['Change', 'Session', 'To find out', 'Observed', 'Reported by the tester', 'Issues']}>
          {list.items.map(x => (
            <tr key={x.id}>
              <td className="buttons">
                <button type="button" aria-label={`Edit: ${nameOf(x)}`} onClick={() => setOpen({ playtest: x })}>
                  Edit
                </button>
              </td>
              <th scope="row" className="text">
                {x.session_date ?? 'Planned'}
                {x.tester_code && <small>Tester {x.tester_code}</small>}
                {x.build && <small>Build {x.build}</small>}
                {x.session_date && !x.consent_note && <small className="warn">No consent note</small>}
              </th>
              <td className="text">{short(x.hypothesis)}</td>
              <td className="text">
                {short(x.observed)}
                {x.duration_minutes !== null && <small>Played {many(x.duration_minutes, 'minute')}</small>}
                {x.replay !== null && <small>Played again unasked: {x.replay ? 'yes' : 'no'}</small>}
              </td>
              <td className="text">
                {short(x.reported)}
                {x.rating !== null && <small>Rating: {x.rating} of 5</small>}
              </td>
              <td className="text">{x.issues.map(i => `${i.title} (${SEVERITIES[i.severity]}, ${STATUSES[i.status]})`).join('\n')}</td>
            </tr>
          ))}
        </Table>
      )}
      {list?.more && (
        <button type="button" onClick={list.more}>
          Show more ({list.items.length} of {list.total} shown)
        </button>
      )}
      {sample && sample.build === build && sample.s.sessions > 0 && (
        <Report key={build} project={project} build={build} summary={sample.s} />
      )}
      {open && <PlaytestForm project={project} builds={builds} {...(open.playtest && { playtest: open.playtest })} close={() => setOpen(null)} />}
    </>
  )
}
