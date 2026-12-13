import { useCallback, useRef, useState } from 'react'
import FullCalendar, { type DatesSetInfo, type EventDropInfo } from '@fullcalendar/react'
import dayGrid from '@fullcalendar/react/daygrid'
import interaction from '@fullcalendar/react/interaction'
import list from '@fullcalendar/react/list'
import classic from '@fullcalendar/react/themes/classic'
import timeGrid from '@fullcalendar/react/timegrid'
import '@fullcalendar/react/skeleton.css'
import '@fullcalendar/react/themes/classic/theme.css'
import '@fullcalendar/react/themes/classic/palette.css'
import { call, callAll } from './api'
import type { CalendarItem, CampaignOut, EventOut, MilestoneOut, PostOut, ReleaseCheckOut, TaskOut } from './api-types'
import { NARROW, type ProjectPage, useApp, useLoad } from './app-context'
import { Cancelled } from './dialogs'
import { EventForm, localZone, saveEvent, saveTimed } from './event-form'
import { CampaignForm, PostForm, STATE } from './marketing'
import { MilestoneForm } from './milestones'
import { CheckForm } from './release-checks'
import { addDays, fromRelease, localDay, TaskForm, words } from './tasks'
import './calendar.css'

/** Entries that record what happened. They are not plans, so they cannot be dragged and show no state. */
const RECORDS: readonly CalendarItem['type'][] = ['milestone_passed', 'post_published']
const PLAIN: readonly CalendarItem['status'][] = [null, 'not_started', 'pending', 'planned', 'scheduled']

/** A tint per type, each with enough contrast for white text; the words say the same. */
const COLORS: Record<CalendarItem['type'], string> = {
  task: '#2d5a88',
  milestone: '#7a5200',
  milestone_passed: '#3f5f3a',
  event: '#5d4a86',
  campaign: '#8a3558',
  post: '#1a6464',
  post_published: '#4b5563',
  launch: '#8f3a1d',
  support: '#4d5a1e',
}

function typeName(x: CalendarItem) {
  switch (x.type) {
    case 'task':
      return 'Task'
    case 'milestone':
      return 'Milestone'
    case 'milestone_passed':
      return 'Passed'
    case 'event':
      return x.label || 'Event'
    case 'campaign':
      return x.label === 'first_day' ? 'Campaign starts' : x.label === 'last_day' ? 'Campaign ends' : 'Campaign'
    case 'post':
      return `${x.label} post`
    case 'post_published':
      return `${x.label} post published`
    case 'launch':
      return 'Launch step'
    case 'support':
      return 'Support review'
  }
}

/** What an entry is and its state are said in words, not only by colour (spec §3). */
function label(x: CalendarItem) {
  const plain = PLAIN.includes(x.status) || RECORDS.includes(x.type)
  const state = x.status && !plain ? ` (${x.status === 'overdue' ? STATE.overdue.toLowerCase() : words(x.status)})` : ''
  return `${typeName(x)}: ${x.external_id ? x.external_id + ' ' : ''}${x.title}${state}${x.relative_days === null ? '' : `, ${fromRelease(x.relative_days)}`}`
}

/** The clock time of an instant in a time zone, as YYYY-MM-DDTHH:MM. */
function clockTime(at: Date, timeZone: string) {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(at)
  const get = (type: string) => parts.find(p => p.type === type)?.value ?? ''
  return `${get('year')}-${get('month')}-${get('day')}T${get('hour')}:${get('minute')}`
}

type Open =
  | { type: 'task'; task: TaskOut }
  | { type: 'milestone'; milestone: MilestoneOut }
  | { type: 'event'; event?: EventOut }
  | { type: 'campaign'; campaign: CampaignOut }
  | { type: 'post'; post: PostOut }
  | { type: 'check'; check: ReleaseCheckOut }

/** start and end (not included) of what is drawn, and of the period in the title; whether it is drawn as an agenda. */
interface Range {
  agenda: boolean
  start: string
  end: string
  first: string
  last: string
}

export default function Calendar({ project }: ProjectPage) {
  const app = useApp()
  const { ask, notify, reload, run } = app
  const [range, setRange] = useState<Range | null>(null)
  const [open, setOpen] = useState<Open | null>(null)
  const items = useRef(new Map<string, CalendarItem>())
  const path = { p: project.id }

  const found = useLoad(
    async signal => {
      if (!range) return null
      const month = { start: range.first, end: range.last, precision: 'month' as const, limit: 100 }
      const [dated, months] = await Promise.all([
        callAll('GET /api/v1/projects/{p}/calendar', { path, query: { start: range.start, end: range.end, today: localDay() }, signal }),
        call('GET /api/v1/projects/{p}/calendar', { path, query: month, signal }),
      ])
      return { dated, months }
    },
    [project.id, range?.start, range?.end, range?.first, range?.last],
  )
  items.current = new Map(found?.dated.map(x => [x.type + x.id, x]))

  const datesSet = useCallback((info: DatesSetInfo) => {
    const [start, end] = [localDay(info.start), localDay(info.end)]
    const [first, last] = [localDay(info.view.currentStart), localDay(info.view.currentEnd)]
    setRange({ agenda: info.view.type.startsWith('list'), start, end, first, last })
  }, [])

  const edit = (x: CalendarItem) =>
    run(async () => {
      const o = { path: { ...path, i: x.id } }
      if (x.type === 'task') {
        setOpen({ type: 'task', task: await call('GET /api/v1/projects/{p}/tasks/{i}', { ...o, query: { today: localDay() } }) })
      } else if (x.type === 'event') {
        setOpen({ type: 'event', event: await call('GET /api/v1/projects/{p}/events/{i}', o) })
      } else if (x.type === 'campaign') {
        setOpen({ type: 'campaign', campaign: await call('GET /api/v1/projects/{p}/campaigns/{i}', o) })
      } else if (x.type === 'post' || x.type === 'post_published') {
        setOpen({ type: 'post', post: await call('GET /api/v1/projects/{p}/posts/{i}', { ...o, query: { today: localDay() } }) })
      } else if (x.type === 'launch' || x.type === 'support') {
        const check = (await callAll('GET /api/v1/projects/{p}/release-checks', { path, query: { kind: x.type } })).find(c => c.id === x.id)
        if (!check) throw new Error('This entry is no longer there. Reload the page.')
        setOpen({ type: 'check', check })
      } else {
        const milestone = (await callAll('GET /api/v1/projects/{p}/milestones', { path })).find(g => g.id === x.id)
        if (!milestone) throw new Error('This milestone is no longer there. Reload the page.')
        setOpen({ type: 'milestone', milestone })
      }
    })

  /** Spec §3: a drag needs confirmation, and moves nothing else. Cancelled or refused, the entry goes back. */
  const move = async (info: EventDropInfo) => {
    const x = items.current.get(info.event.id)
    const { start, end } = info.event
    if (!x || !start) return info.revert()
    try {
      const timed = x.starts.length > 10
      if (timed === info.event.allDay) throw new Error('To switch between whole days and times, open the entry.')
      const from = timed ? localDay(new Date(x.starts)) : x.starts
      const days = (Date.parse(localDay(start) + 'T00:00Z') - Date.parse(from + 'T00:00Z')) / 86_400_000
      const zone = x.timezone ?? localZone()
      const onDays = info.view.type.startsWith('dayGrid')
      // Moved to another day, an event or post keeps its clock time in its own time zone, also across a clock change.
      // Moved on the time grid, it starts at the instant it was dropped on.
      const moved = (stored: string, dropped: Date) => {
        if (!onDays) return clockTime(dropped, zone)
        const at = clockTime(new Date(stored), zone)
        return addDays(at.slice(0, 10), days) + at.slice(10)
      }
      const show = (at: string) => at.replace('T', ' ') + ' ' + zone
      const was = timed ? show(clockTime(new Date(x.starts), zone)) : x.starts
      const to = timed ? show(moved(x.starts, start)) : addDays(x.starts, days)
      const answer = await ask({
        title: 'Change the date?',
        text: `Move “${x.title}” from ${was} to ${to}?\n\n${x.type === 'campaign' ? 'Its posts keep their dates. ' : ''}Nothing else is moved.`,
        ok: 'Change date',
      })
      if (answer === null) return info.revert()
      const { id: i, revision } = { id: x.id, revision: x.revision }
      const at = { path: { ...path, i } }
      if (x.type === 'task') {
        await call('PATCH /api/v1/projects/{p}/tasks/{i}', { ...at, body: { due_date: to, revision } })
      } else if (x.type === 'milestone') {
        await call('PATCH /api/v1/projects/{p}/milestones/{i}', { ...at, body: { target_date: to, revision } })
      } else if (x.type === 'campaign') {
        // Both days move by the same number; a day that is not known stays unknown.
        const body = x.label === 'last_day' ? { end_date: to } : { start_date: to, ...(x.ends && { end_date: addDays(x.ends, days) }) }
        await call('PATCH /api/v1/projects/{p}/campaigns/{i}', { ...at, body: { ...body, revision } })
      } else if (x.type === 'post') {
        const plan = timed ? { scheduled_local: moved(x.starts, start), timezone: zone } : { scheduled_date: to }
        const when = { ...plan, scheduled_fold: null }
        await saveTimed(ask, when, { scheduled_fold: 'Which planned time?' }, w =>
          call('PATCH /api/v1/projects/{p}/posts/{i}', { ...at, query: { today: localDay() }, body: { ...w, revision } }),
        )
      } else {
        const when = timed
          ? {
              start_local: moved(x.starts, start),
              end_local: x.ends && end ? moved(x.ends, end) : null,
              timezone: zone,
            }
          : { start_date: to, end_date: x.ends && addDays(x.ends, days) }
        await saveEvent(ask, when, w =>
          call('PATCH /api/v1/projects/{p}/events/{i}', { ...at, body: { ...w, revision } }),
        )
      }
      await reload()
    } catch (e) {
      info.revert()
      if (!(e instanceof Cancelled)) notify(e)
    }
  }

  /**
   * An agenda repeats an entry on each of its days, and a campaign of weeks would bury everything else. There it is
   * one entry with its days in words, on the first of them in the period.
   */
  const drawn = (x: CalendarItem) => {
    if (range?.agenda && x.type === 'campaign' && x.ends) {
      return { title: `${label(x)}, ${x.starts} to ${x.ends}`, start: x.starts < range.start ? range.start : x.starts }
    }
    // The calendar's end day is the day after the last one.
    return { title: label(x), start: x.starts, end: x.ends ? (x.ends.length === 10 ? addDays(x.ends, 1) : x.ends) : undefined }
  }

  const close = () => setOpen(null)
  const months = found?.months
  return (
    <>
      <button type="button" onClick={() => setOpen({ type: 'event' })}>
        New event
      </button>
      <p className="muted">
        Times are shown in {localZone().replaceAll('_', ' ')}. Drag an entry to change its date, or open it and edit the
        date there.
      </p>
      <div id="calendar" data-color-scheme="dark">
        <FullCalendar
          plugins={[dayGrid, timeGrid, list, interaction, classic]}
          /* In a narrow window, a day of the month is too small for a title. */
          initialView={NARROW.matches ? 'listMonth' : 'dayGridMonth'}
          headerToolbar={{ left: 'prev,next today', center: 'title', right: 'dayGridMonth,timeGridWeek,listMonth' }}
          buttons={{ dayGridMonth: { text: 'Month' }, timeGridWeek: { text: 'Week' }, listMonth: { text: 'Agenda' }, today: { text: 'Today' } }}
          todayHint={(unit: string) => `Today, this ${unit.toLowerCase()}`}
          height="auto"
          dayMaxEvents={4}
          editable
          eventDurationEditable={false}
          eventInteractive
          noEventsText="Nothing with a date in this period"
          datesSet={datesSet}
          events={(found?.dated ?? []).map(x => ({
            id: x.type + x.id,
            ...drawn(x),
            allDay: x.starts.length === 10,
            // A date counted from the release follows it.
            startEditable: !RECORDS.includes(x.type) && x.relative_days === null,
            className: `lc-${x.type}${range?.agenda ? ' lc-agenda' : ''}`,
            color: COLORS[x.type],
          }))}
          eventClick={info => {
            info.jsEvent.preventDefault()
            const x = items.current.get(info.event.id)
            if (x) edit(x)
          }}
          eventDrop={info => void move(info)}
        />
      </div>
      <h2>Month only (no day set)</h2>
      {months && (
        <>
          <p className="muted">
            {months.total
              ? `${months.items.length} of ${months.total} tasks and milestones in this period have a month but no day.`
              : 'Everything in this period has a day.'}
          </p>
          <ul id="monthonly">
            {months.items.map(x => (
              <li key={x.type + x.id}>
                {x.starts} ·{' '}
                <button type="button" onClick={() => edit(x)}>
                  {label(x)}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {open?.type === 'task' && <TaskForm project={project} task={open.task} close={close} />}
      {open?.type === 'milestone' && <MilestoneForm project={project} g={open.milestone} close={close} />}
      {open?.type === 'event' && <EventForm project={project} event={open.event} close={close} />}
      {open?.type === 'campaign' && <CampaignForm project={project} campaign={open.campaign} close={close} />}
      {open?.type === 'check' && <CheckForm project={project} kind={open.check.kind} check={open.check} close={close} />}
      {open?.type === 'post' && (
        <PostForm
          project={project}
          content={{ id: open.post.content_id, title: open.post.content_title }}
          post={open.post}
          close={close}
        />
      )}
    </>
  )
}
