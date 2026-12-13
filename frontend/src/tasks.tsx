import { memo, useState } from 'react'
import { ApiError, call, callAll } from './api'
import type { TaskIn, TaskOut, TaskPatch } from './api-types'
import { type AppState, type ProjectPage, useApp, useLoad } from './app-context'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'

type Status = TaskOut['status']
export const STATUSES: readonly Status[] = ['not_started', 'in_progress', 'blocked', 'done', 'canceled']
const PRIORITIES = ['P0', 'P1', 'P2', 'P3'] as const
export const words = (s: string) => s.replaceAll('_', ' ')
export const choices = (values: readonly string[]): Option[] => values.map(v => [v, words(v)])
const named = (t: { external_id: string | null; title: string }) => (t.external_id ?? '') + ' ' + t.title

/** The user's local date decides what is overdue (spec §3). */
export function localDay(d = new Date()) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** Whole days only: worked out in UTC, so a clock change plays no part. */
export const addDays = (day: string, n: number) => new Date(Date.parse(day + 'T00:00Z') + n * 86_400_000).toISOString().slice(0, 10)

/** Where a task stands from the release day: -7 is "7 days before release". */
export function fromRelease(days: number) {
  if (!days) return 'on release day'
  const n = Math.abs(days)
  return `${n} day${n === 1 ? '' : 's'} ${days < 0 ? 'before' : 'after'} release`
}

const TaskCard = memo(function TaskCard({ t, edit }: { t: TaskOut; edit: (t: TaskOut) => void }) {
  return (
    <article>
      <h3>{named(t)}</h3>
      <small>
        {[t.priority, t.workstream, t.due_date || t.planning_month, words(t.status), t.recurrence_id && 'recurring', t.relative_days !== null && fromRelease(t.relative_days)].filter(Boolean).join(' · ')}
        {t.pinned_rank !== null && <span className="badge">Pinned {t.pinned_rank}</span>}
        {t.overdue && <span className="badge">Overdue</span>}
      </small>
      {t.tentative && (
        <p className="muted">
          Tentative: between {t.tentative.earliest} and {t.tentative.latest}, until the release day is set
        </p>
      )}
      {t.blocked && <p className="warn">Blocked: {t.blocker || 'waiting on a predecessor'}</p>}
      <p>{t.acceptance_criteria}</p>
      <button type="button" aria-label={`Edit: ${named(t).trim()}${t.recurrence_id && t.due_date ? ', ' + t.due_date : ''}`} onClick={() => edit(t)}>
        Edit
      </button>
    </article>
  )
})

/** Task cards with the form their Edit buttons open. */
export function TaskCards({ tasks, project }: ProjectPage & { tasks: TaskOut[] }) {
  const [editing, setEditing] = useState<TaskOut | null>(null)
  return (
    <>
      {tasks.map(t => (
        <TaskCard key={t.id} t={t} edit={setEditing} />
      ))}
      {editing && <TaskForm project={project} task={editing} close={() => setEditing(null)} />}
    </>
  )
}

export function TaskForm({ project, task: t, close }: ProjectPage & { task?: TaskOut; close: () => void }) {
  const app = useApp()
  // Every task can be a parent or a predecessor. The list may arrive after the form opens; until then the form
  // offers the links the task already has.
  const loaded = useLoad(
    async signal => {
      const path = { p: project.id }
      const [tasks, milestones] = await Promise.all([
        callAll('GET /api/v1/projects/{p}/tasks', { path, query: { sort: 'created' }, signal }),
        callAll('GET /api/v1/projects/{p}/milestones', { path, signal }),
      ])
      const others = tasks.filter(x => x.id !== t?.id)
      return {
        tasks: new Map(others.map(x => [x.id, { title: x.title, status: x.status }])),
        choices: others.map((x): Option => [x.id, named(x)]),
        milestones: milestones.map((g): Option => [g.id, g.title]),
      }
    },
    [project.id],
  )
  const known = new Map([
    ...(t?.dependencies ?? []).map(d => [d.predecessor_id, { title: d.title, status: d.status }] as const),
    ...(loaded?.tasks ?? []),
  ])
  const current = (id: string | null | undefined): Option[] => (id ? [[id, 'Loading…']] : [])
  const none: Option = ['', 'None']
  const fields: Field[] = [
    { name: 'title', label: 'Title', value: t?.title },
    { name: 'description', label: 'Description', value: t?.description, type: 'textarea' },
    { name: 'workstream', label: 'Workstream', value: t?.workstream },
    { name: 'priority', label: 'Priority', value: t?.priority ?? 'P1', type: 'select', options: choices(PRIORITIES) },
    { name: 'status', label: 'Status', value: t?.status ?? 'not_started', type: 'select', options: choices(STATUSES) },
    { name: 'planning_month', label: 'Planning month', value: t?.planning_month, type: 'month' },
    { name: 'due_date', label: 'Due date (a deadline; the planning month is not)', value: t?.due_date, type: 'date' },
    {
      name: 'relative_days',
      label: 'Days from release (negative is before it; sets the due date)',
      value: t?.relative_days,
      type: 'number',
    },
    { name: 'estimate_minutes', label: 'Estimated minutes', value: t?.estimate_minutes, type: 'number' },
    { name: 'acceptance_criteria', label: 'Acceptance criteria', value: t?.acceptance_criteria, type: 'textarea' },
    { name: 'completion_note', label: 'Completion evidence / waiver', value: t?.completion_note, type: 'textarea' },
    { name: 'blocker', label: 'Blocker', value: t?.blocker },
    { name: 'pinned_rank', label: 'Priority pin (lower first)', value: t?.pinned_rank, type: 'number' },
    {
      name: 'milestone_id',
      label: 'Milestone',
      value: t?.milestone_id,
      type: 'select',
      options: [none, ...(loaded?.milestones ?? current(t?.milestone_id))],
    },
    {
      name: 'parent_id',
      label: 'Parent task',
      value: t?.parent_id,
      type: 'select',
      options: [none, ...(loaded?.choices ?? current(t?.parent_id))],
    },
    {
      name: 'dependencies',
      label: 'Required predecessors',
      value: t?.dependencies.map(d => d.predecessor_id),
      type: 'multi',
      options: loaded?.choices ?? t?.dependencies.map((d): Option => [d.predecessor_id, named(d)]),
    },
  ]
  const save = async (v: Entered) => {
    const days = v.number('relative_days')
    const due = v.text('due_date')
    // A date that was counted from the release is the server's to work out again, not something the user typed.
    const counted = !!t && t.relative_days !== null && days !== null && due === t.due_date
    const body = {
      title: v.text('title') ?? '',
      description: v.text('description'),
      workstream: v.text('workstream'),
      priority: v.text('priority') as TaskIn['priority'],
      status: v.text('status') as TaskIn['status'],
      planning_month: v.text('planning_month'),
      ...(!counted && { due_date: due }),
      relative_days: days,
      estimate_minutes: v.number('estimate_minutes'),
      acceptance_criteria: v.text('acceptance_criteria'),
      completion_note: v.text('completion_note'),
      blocker: v.text('blocker'),
      pinned_rank: v.number('pinned_rank'),
      milestone_id: v.text('milestone_id'),
      parent_id: v.text('parent_id'),
      dependencies: v.list('dependencies'),
    }
    if (t) await saveTask(app, project.id, t, body, known)
    else await call('POST /api/v1/projects/{p}/tasks', { path: { p: project.id }, body })
  }
  return <FormDialog title={t ? 'Edit task' : 'New task'} fields={fields} save={save} close={close} />
}

/**
 * Save an edit. The server asks for a rationale to reopen a task that done tasks rely on, and for a waiver note
 * on each unfinished predecessor when completing (GA-6): ask the user, then send the same edit again.
 */
async function saveTask(
  { ask, notify }: AppState,
  p: string,
  t: TaskOut,
  edit: Omit<TaskPatch, 'revision'>,
  known: Map<string, { title: string; status: Status }>,
) {
  const body: TaskPatch = { ...edit, revision: t.revision }
  for (;;) {
    try {
      const r = await call('PATCH /api/v1/projects/{p}/tasks/{i}', { path: { p, i: t.id }, body })
      const notes = []
      if (r.affected_dependents?.length) {
        const titles = r.affected_dependents.map(x => x.title).join(', ')
        notes.push('These tasks are still marked done and depend on it: ' + titles + '.')
      }
      if (r.new_due_date !== undefined) {
        notes.push(`The release day changed while it was closed; its due date is now ${r.new_due_date ?? 'not set'}.`)
      }
      if (notes.length) notify(['Reopened.', ...notes].join(' '))
      return
    } catch (e) {
      if (!(e instanceof ApiError)) throw e
      if (e.fields.includes('rationale') && !body.rationale) {
        const why = await ask({
          title: 'Rationale needed',
          text: e.reason,
          ok: 'Save with rationale',
          input: { label: 'Rationale for reopening', type: 'textarea', required: 'Enter a rationale, or cancel.' },
        })
        if (why === null) throw new Cancelled()
        body.rationale = why
      } else if (e.fields.includes('dependencies') && body.status === 'done' && !body.waivers) {
        const waived = new Set(t.dependencies.filter(d => d.waiver_note?.trim()).map(d => d.predecessor_id))
        const unmet = (body.dependencies ?? []).filter(id => !waived.has(id) && known.get(id)?.status !== 'done')
        if (!unmet.length) throw e
        const waivers: Record<string, string> = {}
        for (const id of unmet) {
          const note = await ask({
            title: 'Waiver needed',
            text: `Predecessor “${known.get(id)?.title ?? id}” is not done. To complete this task anyway, record why.`,
            ok: 'Waive and continue',
            input: { label: 'Waiver note', type: 'textarea', required: 'Enter a waiver note, or cancel.' },
          })
          if (note === null) throw new Cancelled()
          waivers[id] = note
        }
        body.waivers = waivers
      } else throw e
    }
  }
}
