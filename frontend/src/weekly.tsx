import { type ReactNode, useEffect, useRef, useState } from 'react'
import { call } from './api'
import type { ProjectOut, WeekFigures, WeeklyReviewItemOut, WeeklyReviewOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { named } from './assets'
import { Cancelled, type Entered, type Field, FormDialog } from './dialogs'
import { Left, money, Table } from './money'
import { usePages } from './paging'
import { addDays, localDay, words } from './tasks'
import { useSettled } from './tasks-page'

/** The Monday of the week that a day is in. */
export const mondayOf = (day: string) => addDays(day, -((new Date(day + 'T00:00Z').getUTCDay() + 6) % 7))
const week = (r: { week_start: string; week_end: string }) => `${r.week_start} to ${r.week_end}`
const PLACES = ['First', 'Second', 'Third']

export const hoursText = (minutes: number | null) =>
  minutes === null ? '' : `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, '0')}`
export function minutesOf(text: string | null) {
  if (text === null) return null
  const t = text.trim()
  const clock = /^(\d{1,3}):([0-5]\d)$/.exec(t)
  if (clock) return Number(clock[1]) * 60 + Number(clock[2])
  if (/^\d{1,3}([.,]\d{1,2})?$/.test(t)) return Math.round(Number(t.replace(',', '.')) * 60)
  throw new Error('Enter the hours worked as 12.5 or 12:30, or leave the field empty.')
}

interface FormProps extends ProjectPage {
  review?: WeeklyReviewOut
  close: () => void
  /** Called with the id of a new review, or with '' when this one was archived. */
  go: (id: string) => void
}

function ReviewForm({ project, review: r, close, go }: FormProps) {
  const { ask, notify } = useApp()
  const p = project.id
  const day: Field[] = r ? [] : [{ name: 'day', label: 'Week (choose any day in it)', value: localDay(), type: 'date' }]
  // Only a help for typing: the hours are never filled in from the Time page.
  const recorded = r?.figures.minutes_recorded ? `; the Time page has ${hoursText(r.figures.minutes_recorded)}` : ''
  const fields: Field[] = [
    ...day,
    { name: 'accomplishments', label: 'Accomplishments', value: r?.accomplishments, type: 'textarea' },
    { name: 'blockers', label: 'Blockers (what held you up)', value: r?.blockers, type: 'textarea' },
    { name: 'lessons', label: 'Lessons', value: r?.lessons, type: 'textarea' },
    { name: 'hours', label: `Hours worked (for example 12.5 or 12:30${recorded})`, value: hoursText(r?.minutes_worked ?? null) },
    ...PLACES.map((n, i): Field => ({ name: `priority${i}`, label: `${n} priority for next week`, value: r?.priorities[i] })),
    { name: 'rest_plan', label: 'Rest (when you take time off)', value: r?.rest_plan, type: 'textarea' },
  ]
  const save = async (v: Entered) => {
    const body = {
      accomplishments: v.text('accomplishments'),
      blockers: v.text('blockers'),
      lessons: v.text('lessons'),
      minutes_worked: minutesOf(v.text('hours')),
      priorities: PLACES.flatMap((_, i) => v.text(`priority${i}`)?.trim() || []),
      rest_plan: v.text('rest_plan'),
    }
    if (r) {
      const path = { p, i: r.id }
      await call('PATCH /api/v1/projects/{p}/reviews/{i}', { path, body: { ...body, revision: r.revision } })
      return
    }
    const chosen = v.text('day')
    if (!chosen) throw new Error('Choose a day in the week you want to review.')
    const query = { today: localDay() }
    go((await call('POST /api/v1/projects/{p}/reviews', { path: { p }, query, body: { ...body, week_start: mondayOf(chosen) } })).id)
  }
  const archive = async () => {
    if (!r) return
    const answer = await ask({
      title: `Archive the review of ${week(r)}?`,
      text: 'It leaves the list, with its texts and figures unchanged. Choose Archived in the list to bring it back. Until then, this week cannot have another review.',
      ok: 'Archive review',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/reviews/{i}', { path: { p, i: r.id }, query: { revision: r.revision } })
    notify(`Archived the review of ${week(r)}.`)
    go('')
  }
  return (
    <FormDialog
      title={r ? `Edit review: ${week(r)}` : 'New weekly review'}
      fields={fields}
      save={save}
      close={close}
      other={r && { label: 'Archive review', action: archive }}
    />
  )
}

function List({ title, empty, items }: { title: string; empty: string; items: string[] }) {
  return (
    <>
      <h4>{title}</h4>
      {items.length ? (
        <ul>
          {items.map((x, i) => (
            <li key={i}>{x}</li>
          ))}
        </ul>
      ) : (
        <p className="muted">{empty}</p>
      )}
    </>
  )
}

function Figures({ f, finished }: { f: WeekFigures; finished: boolean }) {
  const stats: [string, ReactNode][] = [
    ['Tasks completed', `${f.tasks_done} of ${f.tasks}`],
    ['Open tasks', f.tasks_open],
    ['Blocked', f.tasks_blocked],
    ['Overdue', f.tasks_overdue],
    ['Spent in total', money(f.spent.text, f.currency)],
    ['Budget remaining', f.remaining ? <Left amount={f.remaining} currency={f.currency} /> : 'Unset'],
    ['Unresolved risks', f.unresolved_risks],
    ['Highest risk score', f.highest_risk ?? (f.unresolved_risks ? 'Not scored' : 'None')],
    ['Assets without cleared rights', f.unresolved_assets],
  ]
  return (
    <>
      <h3>In this week</h3>
      <List title="Planned in the review before" empty="Nothing was planned." items={f.planned} />
      <List title={`Tasks completed (${f.completed.length})`} empty="None." items={f.completed.map(named)} />
      <List
        title="Milestone reviews"
        empty="None."
        items={f.gate_reviews.map(g => `${named(g)}: ${words(g.decision)}`)}
      />
      <List title="Decisions" empty="None." items={f.decisions.map(d => `${d.question}: ${d.decision}`)} />
      <h4>Spending</h4>
      <p>
        {money(f.spent_in_week.text, f.currency)} ({f.entries_in_week} {f.entries_in_week === 1 ? 'entry' : 'entries'}, after refunds)
      </p>
      {f.minutes_recorded != null && (
        <>
          <h4>Time recorded</h4>
          <p>{f.minutes_recorded ? `${hoursText(f.minutes_recorded)} on the Time page` : 'None.'}</p>
        </>
      )}
      <h3>{finished ? 'The project when the review was finished' : 'The project now'}</h3>
      <div className="stats money">
        {stats.map(([label, value]) => (
          <article key={label}>
            <small>{label}</small>
            <strong>{value}</strong>
          </article>
        ))}
      </div>
    </>
  )
}

/** One review to read: a draft with the figures of now, or a finished one with the figures it kept. */
function Reader({ project, id, go }: ProjectPage & { id: string; go: (id: string) => void }) {
  const { ask, notify, reload, run } = useApp()
  const [editing, setEditing] = useState(false)
  const path = { p: project.id, i: id }
  const r = useLoad(
    signal => call('GET /api/v1/projects/{p}/reviews/{i}', { path, query: { today: localDay() }, signal }),
    [project.id, id],
  )
  const heading = useRef<HTMLHeadingElement>(null)
  const there = !!r
  useEffect(() => heading.current?.focus(), [there])
  const back = (
    <button type="button" onClick={() => go('')}>
      Back to the list
    </button>
  )
  if (!r) return <div className="toolbar">{back}</div>
  const finish = async () => {
    const early = localDay() <= r.week_end ? ' This week is not over yet: what you still do in it will not be counted.' : ''
    const answer = await ask({
      title: `Finish the review of ${week(r)}?`,
      text: `The figures are saved as they are now and never change again.${early} You can still correct your texts, hours and priorities.`,
      ok: 'Finish review',
      cancelFirst: true,
    })
    if (answer === null) return
    const query = { today: localDay() }
    await call('POST /api/v1/projects/{p}/reviews/{i}/finish', { path, query, body: { revision: r.revision } })
    await reload()
    notify(`Finished the review of ${week(r)}.`)
  }
  const texts: [string, string | null][] = [
    ['Accomplishments', r.accomplishments],
    ['Blockers', r.blockers],
    ['Lessons', r.lessons],
    ['Hours worked', r.minutes_worked === null ? null : hoursText(r.minutes_worked)],
    ['Priorities for next week', r.priorities.map((x, i) => `${i + 1}. ${x}`).join('\n') || null],
    ['Rest', r.rest_plan],
  ]
  return (
    <>
      <div className="toolbar">
        {back}
        <button type="button" onClick={() => setEditing(true)}>
          Edit
        </button>
        {!r.finished_at && (
          <button type="button" onClick={() => run(finish)}>
            Finish review
          </button>
        )}
      </div>
      <h2 ref={heading} tabIndex={-1}>
        Week {week(r)}
      </h2>
      <p className={r.finished_at ? 'muted' : 'warn'}>
        {r.finished_at
          ? `Finished ${new Date(r.finished_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}. The figures are as they were then.`
          : 'Draft. The figures follow your changes until you finish the review.'}
      </p>
      <dl>
        {texts.map(([label, text]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{text ?? <span className="muted">Nothing entered</span>}</dd>
          </div>
        ))}
      </dl>
      <Figures f={r.figures} finished={!!r.finished_at} />
      {editing && <ReviewForm project={project} review={r} close={() => setEditing(false)} go={go} />}
    </>
  )
}

type Filter = '' | 'draft' | 'finished' | 'archived'

export function Reviews({ project }: ProjectPage) {
  const { notify, reload, run } = useApp()
  const [reading, setReading] = useState('')
  const [adding, setAdding] = useState(false)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<Filter>('')
  const left = useRef('') // the review just read: its button gets the focus back
  const q = useSettled(search)
  const path = { p: project.id }
  const archived = filter === 'archived'
  const list = usePages<WeeklyReviewItemOut>(
    (cursor, signal) => {
      const finished = filter === 'draft' || filter === 'finished' ? filter === 'finished' : undefined
      return call('GET /api/v1/projects/{p}/reviews', { path, query: { q: q || undefined, finished, archived, cursor }, signal })
    },
    [project.id, q, filter],
  )
  const go = (id: string) => {
    left.current = id ? '' : reading
    setReading(id)
  }
  if (reading) return <Reader key={reading} project={project} id={reading} go={go} />
  const bringBack = async (r: WeeklyReviewItemOut) => {
    await call('POST /api/v1/projects/{p}/reviews/{i}/unarchive', { path: { ...path, i: r.id }, body: { revision: r.revision } })
    await reload()
    notify(`Brought back the review of ${week(r)}.`)
  }
  return (
    <>
      <div className="toolbar">
        <button type="button" onClick={() => setAdding(true)}>
          New weekly review
        </button>
        <input
          type="search"
          placeholder="Search reviews"
          aria-label="Search reviews"
          maxLength={200}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select aria-label="Filter reviews" value={filter} onChange={e => setFilter(e.target.value as Filter)}>
          <option value="">All reviews</option>
          <option value="draft">Drafts</option>
          <option value="finished">Finished</option>
          <option value="archived">Archived</option>
        </select>
      </div>
      <p role="status" className="muted">
        {list && `Showing ${list.items.length} of ${list.total}${q || filter ? ' (filtered)' : ''}`}
      </p>
      {list?.total === 0 && !q && !filter && (
        <p>No weekly reviews yet. Look back on a week: what you did, what held you up, what you learned, and what comes next.</p>
      )}
      {list && list.items.length > 0 && (
        <Table label="Weekly reviews" head={['Read', 'Week', 'Status', 'Hours', 'Accomplishments', 'Priorities for next week']}>
          {list.items.map(r => (
            <tr key={r.id}>
              <td className="buttons">
                {r.archived_at ? (
                  <button type="button" aria-label={`Bring back: ${week(r)}`} onClick={() => run(() => bringBack(r))}>
                    Bring back
                  </button>
                ) : (
                  <button
                    type="button"
                    aria-label={`Read: ${week(r)}`}
                    ref={el => {
                      if (!el || left.current !== r.id) return
                      left.current = ''
                      el.focus()
                    }}
                    onClick={() => go(r.id)}
                  >
                    Read
                  </button>
                )}
              </td>
              <th scope="row">{week(r)}</th>
              <td>{r.finished_at ? 'Finished' : 'Draft'}</td>
              <td className="amount">{hoursText(r.minutes_worked)}</td>
              <td className="text">{r.accomplishments}</td>
              <td className="text">{r.priorities.join('\n')}</td>
            </tr>
          ))}
        </Table>
      )}
      {list?.more && (
        <button type="button" onClick={list.more}>
          Show more ({list.items.length} of {list.total} shown)
        </button>
      )}
      {adding && <ReviewForm project={project} close={() => setAdding(false)} go={go} />}
    </>
  )
}

/** On the Overview: the latest finished review, and a reminder when last week has none. */
export function LatestReview({ project, latest }: { project: ProjectOut; latest: WeeklyReviewItemOut | undefined }) {
  const { setPage } = useApp()
  const lastWeek = addDays(mondayOf(localDay()), -7)
  const started = project.created_at ? localDay(new Date(project.created_at.replace(' ', 'T') + 'Z')) : '' // a new project has no last week
  const due = started <= addDays(lastWeek, 6) && (!latest || latest.week_start < lastWeek)
  return (
    <>
      <h2>Weekly review</h2>
      {latest && (
        <article>
          <h3>Week {week(latest)}</h3>
          {latest.priorities.length > 0 ? (
            <>
              <small>Priorities for the week after</small>
              <ol>
                {latest.priorities.map((x, i) => (
                  <li key={i}>{x}</li>
                ))}
              </ol>
            </>
          ) : (
            <p className="muted">No priorities entered.</p>
          )}
        </article>
      )}
      {due && <p>Last week (from {lastWeek}) has no finished review yet.</p>}
      {!latest && !due && <p className="muted">No finished review yet.</p>}
      <button type="button" onClick={() => setPage('Reviews')}>
        Open reviews
      </button>
    </>
  )
}
