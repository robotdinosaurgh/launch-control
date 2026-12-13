import { useState } from 'react'
import { call, callAll } from './api'
import type { MovedItem, ProjectOut, RebaselinePreviewOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { Cancelled, type Entered, type Field, FormDialog } from './dialogs'
import { localDay, TaskCards } from './tasks'

const LISTED = 15

/** A span is a guess from the preferred month, and says so; a single day is firm. */
const dates = (s: MovedItem['before']) =>
  !s ? 'no date' : s.earliest === s.latest ? s.earliest : `between ${s.earliest} and ${s.latest} (tentative)`

const TYPES: Record<MovedItem['type'], string> = { task: '', milestone: 'Milestone ', launch: 'Launch step ', support: 'Support review ' }

/** What a preview found, for the question before the change. */
export function impactText({ total, items }: RebaselinePreviewOut) {
  if (!total) return 'No dates change.'
  const lines = items.slice(0, LISTED).map(t => `${TYPES[t.type]}“${t.title}”: ${dates(t.before)} → ${dates(t.after)}`)
  if (total > lines.length) lines.push(`and ${total - lines.length} more`)
  return (total === 1 ? 'One date changes:' : `${total} dates change:`) + '\n' + lines.join('\n')
}

type Day = 'planned' | 'actual'

/** What differs between planning the release and recording it. Both show first which dates move. */
const DAYS = {
  planned: {
    title: 'Planned release day',
    label: 'Planned release day (blank if not known)',
    same: 'The planned release day is not changed.',
    set: (day: string) => `Set the planned release day to ${day}?`,
    clear: 'Clear the planned release day?',
    ok: ['Set planned day', 'Clear planned day'],
    done: (day: string | null) => (day ? `Planned release day set to ${day}` : 'Planned release day cleared'),
  },
  actual: {
    title: 'Release',
    label: 'The day the game was released (blank if it was not released)',
    same: 'The release is not changed.',
    set: (day: string) => `Record that the game was released on ${day}?`,
    clear: 'Take back the release?',
    ok: ['Record release', 'Take back release'],
    done: (day: string | null) => (day ? `Release recorded for ${day}` : 'Release taken back'),
  },
} as const

/** The planned day has come and gone, and nobody has said whether the game was released. */
export const planPassed = (p: ProjectOut) =>
  !p.actual_release_date && !!p.planned_release_date && p.planned_release_date < localDay()
export const planPassedText = (p: ProjectOut) =>
  `The planned release day ${p.planned_release_date} has passed. If the game was released, record it. If not, change the planned day.`

function ReleaseForm({ project: p, day: which, close }: ProjectPage & { day: Day; close: () => void }) {
  const { ask, notify } = useApp()
  const words = DAYS[which]
  const stored = which === 'planned' ? p.planned_release_date : p.actual_release_date
  // For a planned day that has passed, the release is suggested, not recorded: the user still confirms it.
  const value = stored ?? (which === 'actual' && planPassed(p) ? p.planned_release_date : null)
  const save = async (v: Entered) => {
    const day = v.text('day')
    if (day === stored) throw new Error(words.same)
    const path = { p: p.id }
    const change = which === 'planned' ? { release_date: day } : { actual_release_date: day }
    const found = await call('POST /api/v1/projects/{p}/rebaseline/preview', { path, body: change })
    const answer = await ask({
      title: day ? words.set(day) : words.clear,
      text: `${impactText(found)}\n\nOnly what is counted from the release changes: open tasks, launch steps and support reviews, and milestones not yet passed. Everything else stays as it is.`,
      ok: words.ok[day ? 0 : 1],
    })
    if (answer === null) throw new Cancelled()
    const { moved } = await call('POST /api/v1/projects/{p}/rebaseline/commit', {
      path,
      body: { ...change, digest: found.digest, revision: found.revision },
    })
    notify(`${words.done(day)}. Dates changed: ${moved}.`)
  }
  const fields: Field[] = [{ name: 'day', label: words.label, value, type: 'date' }]
  return <FormDialog title={words.title} fields={fields} save={save} close={close} ok="Show changes" />
}

export const releaseText = (p: ProjectOut) =>
  p.actual_release_date
    ? `Released on ${p.actual_release_date}. ${p.planned_release_date ? `Planned release day: ${p.planned_release_date}.` : 'No day was planned.'}`
    : p.planned_release_date
      ? `Planned release day: ${p.planned_release_date}`
      : p.preferred_release_month
        ? `Preferred release month: ${p.preferred_release_month}. Dates counted from it are tentative until a release day is planned.`
        : 'No release month or day is set.'

/** The planned and the actual release day, and the tasks counted from them, on the Roadmap and the Release page. */
export function Release({ project }: ProjectPage) {
  const [editing, setEditing] = useState<Day | null>(null)
  const tasks = useLoad(
    signal =>
      callAll('GET /api/v1/projects/{p}/tasks', {
        path: { p: project.id },
        query: { relative: true, sort: 'release', today: localDay() },
        signal,
      }),
    [project.id],
  )
  return (
    <section id="release" aria-label="Release day">
      <h2>Release day</h2>
      <p>{releaseText(project)}</p>
      {planPassed(project) && <p className="warn">{planPassedText(project)}</p>}
      {!project.actual_release_date && (
        <button type="button" onClick={() => setEditing('planned')}>
          {project.planned_release_date ? 'Change planned day' : 'Plan release day'}
        </button>
      )}
      <button type="button" onClick={() => setEditing('actual')}>
        {project.actual_release_date ? 'Correct release' : 'Record release'}
      </button>
      {tasks && (
        <details>
          <summary>Tasks counted from the release ({tasks.length})</summary>
          {tasks.length ? (
            <TaskCards tasks={tasks} project={project} />
          ) : (
            <p>None yet. Enter “Days from release” in a task.</p>
          )}
        </details>
      )}
      {editing && <ReleaseForm project={project} day={editing} close={() => setEditing(null)} />}
    </section>
  )
}
