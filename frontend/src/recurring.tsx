import { useState } from 'react'
import { ApiError, call, callAll } from './api'
import type { RecurrenceOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { Cancelled, type Entered, type Field, FormDialog } from './dialogs'
import { addDays, localDay } from './tasks'

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`
const inWeeks = (days: number) => days % 7 === 0

function schedule({ interval_days: days, anchor_date }: RecurrenceOut) {
  if (!days) return 'No schedule yet'
  const [n, unit] = inWeeks(days) ? [days / 7, 'week'] : [days, 'day']
  return `Every ${n === 1 ? unit : plural(n, unit)} from ${anchor_date}`
}

function RecurrenceForm({ project, rule: r, close }: ProjectPage & { rule?: RecurrenceOut; close: () => void }) {
  const { ask, notify } = useApp()
  const days = r?.interval_days
  const weeks = !days || inWeeks(days)
  const fields: Field[] = [
    { name: 'title', label: 'Title', value: r?.title },
    { name: 'cadence', label: 'How often, in words (a note; it sets no dates)', value: r?.cadence },
    { name: 'interval_days', label: 'Repeats every', value: days && weeks ? days / 7 : days, type: 'number' },
    {
      name: 'unit',
      label: 'Unit',
      value: weeks ? '7' : '1',
      type: 'select',
      options: [
        ['7', 'weeks'],
        ['1', 'days'],
      ],
    },
    { name: 'anchor_date', label: 'First day (the others are counted from it)', value: r?.anchor_date, type: 'date' },
    { name: 'workstream', label: 'Workstream', value: r?.workstream },
    { name: 'acceptance_criteria', label: 'Acceptance criteria', value: r?.acceptance_criteria, type: 'textarea' },
  ]
  const save = async (v: Entered) => {
    const every = v.number('interval_days')
    const body = {
      title: v.text('title') ?? '',
      cadence: v.text('cadence') ?? '',
      interval_days: every === null ? null : every * Number(v.text('unit')),
      anchor_date: v.text('anchor_date'),
      workstream: v.text('workstream'),
      acceptance_criteria: v.text('acceptance_criteria'),
    }
    const p = project.id
    if (r) {
      const path = { p, i: r.id }
      await call('PATCH /api/v1/projects/{p}/recurrences/{i}', { path, body: { ...body, revision: r.revision } })
    } else {
      await call('POST /api/v1/projects/{p}/recurrences', { path: { p }, body })
    }
  }
  const archive = async () => {
    if (!r) return
    const answer = await ask({
      title: `Archive “${r.title}”?`,
      text: 'No more tasks can be created from it, and it cannot be brought back in the app yet. The tasks it already created stay as they are.',
      ok: 'Archive recurring task',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/recurrences/{i}', {
      path: { p: project.id, i: r.id },
      query: { revision: r.revision },
    })
    notify(`Archived “${r.title}”.`)
  }
  return (
    <FormDialog
      title={r ? 'Edit recurring task' : 'New recurring task'}
      fields={fields}
      save={save}
      close={close}
      other={r && { label: 'Archive recurring task', action: archive }}
    />
  )
}

/** Choose a period, see the days, then create. Tasks are never created without this question. */
function CreateTasksForm({ project, rule: r, close }: ProjectPage & { rule: RecurrenceOut; close: () => void }) {
  const { ask, notify } = useApp()
  const [first] = useState(() => [localDay(), r.anchor_date ?? ''].sort()[1] ?? '')
  const fields: Field[] = [
    { name: 'start', label: 'From', value: first, type: 'date' },
    { name: 'end', label: 'To (included)', value: addDays(first, Math.max(28, r.interval_days ?? 0)), type: 'date' },
  ]
  const save = async (v: Entered) => {
    const path = { p: project.id, i: r.id }
    const range = { start: v.text('start') ?? '', end: v.text('end') ?? '' }
    for (const [field, message] of [
      ['start', 'Enter the first day of the period'],
      ['end', 'Enter the last day of the period'],
    ] as const) {
      if (!range[field]) throw new ApiError(message, 422, message, [field])
    }
    const found = await call('GET /api/v1/projects/{p}/recurrences/{i}/occurrences', { path, query: range })
    const days = found.items.filter(x => !x.task_id).map(x => x.date)
    const there = found.items.length - days.length
    if (!found.items.length) throw new Error('It does not fall on any day in this period. Choose a longer one.')
    if (!days.length) throw new Error('Every day it falls on in this period already has its task.')
    const answer = await ask({
      title: `Create ${plural(days.length, 'task')}?`,
      text: [
        `“${r.title}”, due on:`,
        days.join(', '),
        there && `${plural(there, 'other day')} in this period already ${there === 1 ? 'has its task' : 'have their tasks'}; nothing is added there.`,
        found.off_schedule &&
          `This period also has ${plural(found.off_schedule, 'task')} from an earlier schedule. They stay as they are.`,
      ]
        .filter(Boolean)
        .join('\n\n'),
      ok: 'Create tasks',
    })
    if (answer === null) throw new Cancelled()
    const body = { ...range, revision: found.revision }
    const { created } = await call('POST /api/v1/projects/{p}/recurrences/{i}/tasks', { path, body })
    notify(`Created ${plural(created.length, 'task')} for “${r.title}”.`)
  }
  return <FormDialog title={'Create tasks: ' + r.title} fields={fields} save={save} close={close} ok="Show days" />
}

/** The recurring tasks of a project, on the Roadmap. */
export function RecurringTasks({ project }: ProjectPage) {
  const [open, setOpen] = useState<{ what: 'edit' | 'create'; rule?: RecurrenceOut } | null>(null)
  const rules = useLoad(
    signal => callAll('GET /api/v1/projects/{p}/recurrences', { path: { p: project.id }, signal }),
    [project.id],
  )
  const close = () => setOpen(null)
  return (
    <>
      <h2>Recurring tasks</h2>
      <button type="button" onClick={() => setOpen({ what: 'edit' })}>
        New recurring task
      </button>
      {rules?.map(r => (
        <article key={r.id} className="recurring">
          <h3>{(r.external_id ?? '') + ' ' + r.title}</h3>
          <small>{[schedule(r), r.cadence && `“${r.cadence}”`, r.workstream].filter(Boolean).join(' · ')}</small>
          <p>{r.acceptance_criteria}</p>
          {r.interval_days && (
            <button type="button" aria-label={`Create tasks: ${r.title}`} onClick={() => setOpen({ what: 'create', rule: r })}>
              Create tasks
            </button>
          )}{' '}
          <button
            type="button"
            aria-label={`${r.interval_days ? 'Edit' : 'Set schedule'}: ${r.title}`}
            onClick={() => setOpen({ what: 'edit', rule: r })}
          >
            {r.interval_days ? 'Edit' : 'Set schedule'}
          </button>
        </article>
      ))}
      {open?.what === 'edit' && (
        <RecurrenceForm project={project} {...(open.rule && { rule: open.rule })} close={close} />
      )}
      {open?.what === 'create' && open.rule && <CreateTasksForm project={project} rule={open.rule} close={close} />}
    </>
  )
}
