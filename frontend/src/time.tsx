import { useEffect, useState } from 'react'
import { ApiError, call, callAll } from './api'
import type { SharedTime, TaskTimeOut, TimeSessionIn, TimeSessionOut } from './api-types'
import { isHidden, type ProjectPage, useApp, useLoad } from './app-context'
import { named } from './assets'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { localZone, saveTimed } from './event-form'
import { Table } from './money'
import { usePages } from './paging'
import { addDays, localDay, words } from './tasks'
import { useSettled } from './tasks-page'
import { hoursText, minutesOf, mondayOf } from './weekly'

// The server stores when a session started, the running one too. This page only shows how long ago that is, so closing
// or reloading it changes nothing.

const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`
const isDay = (stamp: string) => stamp.length === 10
/** A UTC time as the day and the time on the user's clock. */
function local(stamp: string): [day: string, time: string] {
  const d = new Date(stamp)
  return [localDay(d), `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`]
}
function when({ started_at, ended_at }: Pick<SharedTime, 'started_at' | 'ended_at'>) {
  if (isDay(started_at)) return started_at
  const [day, from] = local(started_at)
  if (!ended_at) return `${day}, since ${from}`
  const [lastDay, to] = local(ended_at)
  return `${day}, ${from} to ${lastDay === day ? '' : `${lastDay}, `}${to}`
}
const minutesSince = (stamp: string) => Math.max(0, Math.floor((Date.now() - Date.parse(stamp)) / 60_000))

const WHEN = ['day', 'start_local', 'end_local', 'end_day', 'duration_minutes'] as const

function SessionForm({ project, session: x, close }: ProjectPage & { session?: TimeSessionOut; close: () => void }) {
  const { ask, notify } = useApp()
  const p = project.id
  const today = localDay()
  const running = !!x && x.duration_minutes === null
  // The tasks may arrive after the form opens; until then the form offers the one the session already has.
  const tasks = useLoad(signal => callAll('GET /api/v1/projects/{p}/tasks', { path: { p }, query: { sort: 'created' }, signal }), [p])
  const [day, from] = !x ? [today, ''] : isDay(x.started_at) ? [x.started_at, ''] : local(x.started_at)
  const [lastDay, to] = x?.ended_at ? local(x.ended_at) : ['', '']
  // The time worked is shown only where it says something that the start and the end do not.
  const span = x?.ended_at ? (Date.parse(x.ended_at) - Date.parse(x.started_at)) / 60_000 : null
  const worked = !x || x.duration_minutes === span ? '' : hoursText(x.duration_minutes)
  const shown = { day, start_local: from, end_local: to, end_day: lastDay === day ? '' : lastDay, duration_minutes: worked }
  const listed = (tasks ?? []).map((t): Option => [t.id, `${named(t)} (${words(t.status)})`])
  if (x?.task && !listed.some(([id]) => id === x.task_id)) listed.unshift([x.task.id, named(x.task)])
  const fields: Field[] = [
    { name: 'day', label: 'Day', value: shown.day, type: 'date' },
    {
      name: 'start_local',
      label: running ? 'Start time' : 'Start time (leave both times blank if you only know how long)',
      value: shown.start_local,
      type: 'time',
    },
    { name: 'end_local', label: running ? 'End time (blank: the timer runs on)' : 'End time', value: shown.end_local, type: 'time' },
    { name: 'end_day', label: 'Day it ended (only if it went past midnight)', value: shown.end_day, type: 'date' },
    {
      name: 'duration_minutes',
      label: 'Time worked, for example 1.5 or 1:30 (blank: from start to end; enter less if you took breaks)',
      value: shown.duration_minutes,
    },
    { name: 'task_id', label: 'Task', value: x?.task_id, type: 'select', options: [['', 'No task'], ...listed] },
    { name: 'notes', label: 'Notes', value: x?.notes, type: 'textarea' },
  ]
  const times = (v: Entered): Partial<TimeSessionIn> => {
    // Without a change the stored times stay exactly as they are, also one that the clock shows twice.
    if (x && WHEN.every(k => (v.text(k) ?? '') === shown[k])) return {}
    const refuse = (message: string, field: string) => new ApiError(message, 422, message, [field])
    const [first, start, end, last] = [v.text('day'), v.text('start_local'), v.text('end_local'), v.text('end_day')]
    const none = { day: null, start_local: null, end_local: null, timezone: null, start_fold: null, end_fold: null }
    const duration_minutes = minutesOf(v.text('duration_minutes'))
    if (!first) throw refuse('Enter the day of the session', 'day')
    if (last && !end) throw refuse('Enter an end time too, or clear the day it ended', 'end_local')
    if (!start) {
      if (end) throw refuse('Enter a start time too, or clear the end time', 'start_local')
      return { ...none, day: first, duration_minutes }
    }
    return {
      ...none,
      start_local: `${first}T${start.slice(0, 5)}`,
      end_local: end && `${last ?? first}T${end.slice(0, 5)}`,
      timezone: localZone(),
      duration_minutes,
    }
  }
  const save = async (v: Entered) => {
    const about = { task_id: v.text('task_id'), notes: v.text('notes') }
    const query = { today }
    const write = (w: Partial<TimeSessionIn>) =>
      x
        ? call('PATCH /api/v1/projects/{p}/time-sessions/{i}', { path: { p, i: x.id }, query, body: { ...about, ...w, revision: x.revision } })
        : call('POST /api/v1/projects/{p}/time-sessions', { path: { p }, query, body: { ...about, ...w } })
    const folds = { start_fold: 'Which start time?', end_fold: 'Which end time?' }
    await saveTimed(ask, times(v), folds, async w => {
      try {
        await write(w)
      } catch (e) {
        if (!(e instanceof ApiError) || !e.fields.includes('allow_overlap')) throw e
        const text = `${e.reason}.\n\nIf you save it anyway, the time they share is counted in both.`
        if ((await ask({ title: 'Two sessions at the same time?', text, ok: 'Save anyway', cancelFirst: true })) === null) throw new Cancelled()
        await write({ ...w, allow_overlap: true })
      }
    })
  }
  const archive = async () => {
    if (!x) return
    const answer = await ask({
      title: `Archive this session (${when(x)})?`,
      text: 'Its time is no longer counted. It cannot be brought back in the app yet, and it stays in backups and exports.',
      ok: 'Archive session',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/time-sessions/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    notify(`Archived a session (${when(x)}).`)
  }
  return (
    <FormDialog
      title={running ? 'Edit timer' : x ? 'Edit session' : 'New session'}
      fields={fields}
      save={save}
      close={close}
      intro={running && <p className="muted">If you forgot to stop the timer, enter when you stopped working. That ends it.</p>}
      other={x && !running ? { label: 'Archive session', action: archive } : undefined}
    />
  )
}

/** How long the timer has been running. Not announced while it counts. */
function Elapsed({ since }: { since: string }) {
  const [, tick] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => tick(n => n + 1), 5000)
    return () => clearInterval(timer)
  }, [])
  const minutes = minutesSince(since)
  return (
    <>
      <p>
        <strong>{hoursText(minutes)}</strong> since {when({ started_at: since, ended_at: null }).replace(', since ', ', ')}
      </p>
      {minutes > 12 * 60 && (
        <p className="warn">The timer has been running for more than 12 hours. If you forgot to stop it, choose Edit timer and enter when you stopped.</p>
      )}
    </>
  )
}

function Timer({ project, edit }: ProjectPage & { edit: (x: TimeSessionOut) => void }) {
  const { ask, notify, reload, run } = useApp()
  const [task, setTask] = useState('')
  const [notes, setNotes] = useState('')
  const p = project.id
  const timer = useLoad(signal => call('GET /api/v1/projects/{p}/timer', { path: { p }, signal }), [p])
  // Thousands of tasks take a while to arrive. The timer does not wait for them.
  const tasks = useLoad(
    signal => callAll('GET /api/v1/projects/{p}/tasks', { path: { p }, query: { open: true, today: localDay() }, signal }),
    [p],
  )
  if (!timer) return null
  const x = timer.running
  const start = async () => {
    // A task that was finished or archived since is no longer offered.
    const task_id = tasks?.some(t => t.id === task) ? task : null
    await call('POST /api/v1/projects/{p}/timer', { path: { p }, body: { task_id, notes } })
    setNotes('')
    await reload()
    notify('The timer is running.')
  }
  const stop = async (x: TimeSessionOut) => {
    const r = await call('POST /api/v1/projects/{p}/time-sessions/{i}/stop', { path: { p, i: x.id }, body: { revision: x.revision } })
    await reload()
    notify(`Recorded ${hoursText(r.minutes)}.${r.overlaps ? ` It shares time with ${many(r.overlaps, 'other session')}.` : ''}`)
  }
  const discard = async (x: TimeSessionOut) => {
    const text = `It started ${local(x.started_at).join(', ')}. None of its time is recorded.`
    if ((await ask({ title: 'Discard the running timer?', text, ok: 'Discard timer', cancelFirst: true })) === null) return
    await call('DELETE /api/v1/projects/{p}/time-sessions/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    await reload()
    notify('Discarded the timer.')
  }
  return (
    <section aria-labelledby="timertitle" className="panel">
      <h2 id="timertitle">Timer: {x ? 'running' : 'not running'}</h2>
      {x ? (
        <>
          <Elapsed since={x.started_at} />
          <p>
            {x.task ? named(x.task) : 'No task'}
            {x.notes && `: ${x.notes}`}
          </p>
          {x.overlaps.length > 0 && <p className="warn">Shares time with {x.overlaps.map(when).join('; ')}</p>}
          <div className="toolbar">
            <button type="button" onClick={() => run(() => stop(x))}>
              Stop timer
            </button>
            <button type="button" onClick={() => edit(x)}>
              Edit timer
            </button>
            <button type="button" onClick={() => run(() => discard(x))}>
              Discard timer
            </button>
          </div>
        </>
      ) : (
        <form
          onSubmit={e => {
            e.preventDefault()
            run(start)
          }}
        >
          <div className="columns">
            <label>
              Task for the timer
              <select value={task} onChange={e => setTask(e.target.value)}>
                <option value="">{tasks ? 'No task' : 'No task (the list is loading…)'}</option>
                {tasks?.map(t => (
                  <option key={t.id} value={t.id}>
                    {named(t)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Note for the timer
              <input value={notes} maxLength={500} onChange={e => setNotes(e.target.value)} />
            </label>
          </div>
          <div className="toolbar">
            <button>Start timer</button>
          </div>
        </form>
      )}
    </section>
  )
}

const PERIODS = { week: 'This week', last_week: 'Last week', month: 'This month', all: 'All time' } as const
type Period = keyof typeof PERIODS
/** The first and the last day. Nothing can be recorded for later than today. */
function daysOf(period: Period) {
  const today = localDay()
  const monday = mondayOf(today)
  if (period === 'all') return {}
  const [start, end] =
    period === 'week' ? [monday, today] : period === 'last_week' ? [addDays(monday, -7), addDays(monday, -1)] : [today.slice(0, 8) + '01', today]
  return { start, end, timezone: localZone() }
}

export function Time({ project }: ProjectPage) {
  const [open, setOpen] = useState<{ session?: TimeSessionOut } | null>(null)
  const [period, setPeriod] = useState<Period>('week')
  const [search, setSearch] = useState('')
  const q = useSettled(search)
  const path = { p: project.id }
  const query = daysOf(period)
  // With its period, so that the totals of one are never shown under the name of another.
  const total = useLoad(
    async signal => ({ period, s: await call('GET /api/v1/projects/{p}/time-summary', { path, query, signal }) }),
    [project.id, period],
  )
  const tasks = usePages<TaskTimeOut>(
    (cursor, signal) => call('GET /api/v1/projects/{p}/time-by-task', { path, query: { ...query, cursor }, signal }),
    [project.id, period],
  )
  const list = usePages<TimeSessionOut>(
    (cursor, signal) => call('GET /api/v1/projects/{p}/time-sessions', { path, query: { ...query, q: q || undefined, cursor }, signal }),
    [project.id, period, q],
  )
  const s = total?.period === period ? total.s : null
  return (
    <>
      <Timer project={project} edit={session => setOpen({ session })} />
      <div className="toolbar">
        <button type="button" onClick={() => setOpen({})}>
          New session
        </button>
        <select aria-label="Period" value={period} onChange={e => setPeriod(e.target.value as Period)}>
          {Object.entries(PERIODS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <input
          type="search"
          placeholder="Search sessions"
          aria-label="Search sessions"
          maxLength={200}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
      </div>
      {s && (
        <section aria-labelledby="totaltitle" className="panel">
          <h2 id="totaltitle">Recorded: {PERIODS[period]}</h2>
          <p>
            <strong>{hoursText(s.minutes)}</strong> in {many(s.sessions, 'session')}
            {s.minutes_without_task > 0 && `, ${hoursText(s.minutes_without_task)} of it without a task`}
          </p>
          {s.overlapping > 0 && (
            <p className="warn">{many(s.overlapping, 'session')} at the same time as another. The time they share is counted in each.</p>
          )}
          {tasks && tasks.items.length > 0 && (
            <Table label="Time by task" head={['Task', 'Status', 'Recorded', 'In total', 'Estimate']}>
              {tasks.items.map(t => (
                <tr key={t.id}>
                  <th scope="row" className="text">
                    {named(t)}
                  </th>
                  <td>{words(t.status)}</td>
                  <td className="amount">{hoursText(t.minutes)}</td>
                  <td className="amount">{hoursText(t.total_minutes)}</td>
                  <td className="amount">{t.estimate_minutes === null ? 'None' : hoursText(t.estimate_minutes)}</td>
                </tr>
              ))}
            </Table>
          )}
          {tasks?.more && (
            <button type="button" onClick={tasks.more}>
              Show more tasks ({tasks.items.length} of {tasks.total} shown)
            </button>
          )}
        </section>
      )}
      <p role="status" className="muted">
        {list && `Showing ${list.items.length} of ${list.total}${q ? ' (filtered)' : ''}`}
      </p>
      {list?.total === 0 && !q && (
        <p>
          {period === 'all'
            ? 'No time recorded yet. Start the timer, or enter a session that is over.'
            : 'No time recorded in this period.'}
        </p>
      )}
      {list && list.items.length > 0 && (
        <Table label="Sessions" head={['Change', 'When', 'Time worked', 'Task', 'Notes']}>
          {list.items.map(x => (
            <tr key={x.id}>
              <td className="buttons">
                <button type="button" aria-label={`Edit: ${when(x)}`} onClick={() => setOpen({ session: x })}>
                  Edit
                </button>
              </td>
              <th scope="row" className="text">
                {when(x)}
                {x.overlaps.length > 0 && <small className="warn">Shares time with {x.overlaps.map(when).join('; ')}</small>}
              </th>
              <td className="amount">{hoursText(x.duration_minutes)}</td>
              <td className="text">{x.task && named(x.task)}</td>
              <td className="text">{x.notes}</td>
            </tr>
          ))}
        </Table>
      )}
      {list?.more && (
        <button type="button" onClick={list.more}>
          Show more ({list.items.length} of {list.total} shown)
        </button>
      )}
      {open && <SessionForm project={project} {...(open.session && { session: open.session })} close={() => setOpen(null)} />}
    </>
  )
}

/** On the Overview, so that a running timer is not forgotten. It is there too when the Time page is hidden. */
export function TimerNote({ project, running: x }: ProjectPage & { running: TimeSessionOut | null }) {
  if (!x) return null
  const where = isHidden('Time', project) ? 'To stop it, show the Time page again in Settings.' : 'Stop it on the Time page.'
  return (
    <p className="warn">
      The timer has been running since {local(x.started_at).join(', ')}. {where}
    </p>
  )
}
