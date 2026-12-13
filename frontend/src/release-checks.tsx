import { useState } from 'react'
import { call } from './api'
import type { ReleaseCheckIn, ReleaseCheckOut } from './api-types'
import { type ProjectPage, useApp } from './app-context'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { Table } from './money'
import { usePages } from './paging'
import { fromRelease, localDay } from './tasks'

type Status = ReleaseCheckOut['status']
export type CheckKind = ReleaseCheckOut['kind']
const STATUSES: Record<Status, string> = { open: 'Open', done: 'Done', waived: 'Waived' }

/** The three lists of the Release page (D-062, D-063). */
const LISTS: Record<
  CheckKind,
  { heading: string; table: string; one: string; title: string; done: string; waived: string; result: string; column: string; intro?: string; empty: string }
> = {
  gate: {
    heading: 'Release checklist',
    table: 'Checks',
    one: 'check',
    title: 'Check (what must be true before the release)',
    done: 'Done, with evidence',
    waived: 'Waived: the release goes on without it, with a reason',
    result: 'Evidence (only when done: what shows it, for example the build, the result or a link)',
    column: 'Evidence or reason',
    empty: 'No checks yet. Enter what must be true before you release, for example that a save from the last build still loads.',
  },
  launch: {
    heading: 'Launch-day checklist',
    table: 'Launch steps',
    one: 'launch step',
    title: 'Step (what to do for the launch)',
    done: 'Done',
    waived: 'Left out, with a reason',
    result: 'Note (only when done; can stay blank)',
    column: 'Note or reason',
    intro: 'What to do up to and on the release day. It does not hold up the release gate, and finishing it does not record the release.',
    empty: 'No steps yet. Enter what you will do on the day, for example press the release button in the store, or announce the launch.',
  },
  support: {
    heading: 'Support reviews',
    table: 'Reviews after the release',
    one: 'support review',
    title: 'Review (what to look at)',
    done: 'Done, with what it found',
    waived: 'Left out, with a reason',
    result: 'Findings (only when done: what the review found and what follows from it)',
    column: 'Findings or reason',
    intro: 'When to look at how the game is doing after the release, for example at crashes, reviews and refunds.',
    empty: 'No support reviews yet. Enter for example a review of crash reports 1 day after the release, and one of refunds after 14.',
  },
}

export function overdueChecks(kind: 'launch' | 'support', n: number) {
  const one = LISTS[kind].one
  return `${n === 1 ? `One ${one} is still open after its day` : `${n} ${one}s are still open after their days`}. See the Release page.`
}

export function CheckForm({ project, kind, check: x, close }: ProjectPage & { kind: CheckKind; check?: ReleaseCheckOut; close: () => void }) {
  const { ask, notify } = useApp()
  const p = project.id
  const list = LISTS[kind]
  const gate = kind === 'gate'
  const statuses: Option[] = [
    ['open', 'Open'],
    ['done', list.done],
    ['waived', list.waived],
  ]
  const fields: Field[] = [
    { name: 'title', label: list.title, value: x?.title },
    gate
      ? {
          name: 'required',
          label: 'Required',
          value: x?.required === false ? 'no' : 'yes',
          type: 'select',
          options: [
            ['yes', 'Yes: the release gate does not pass while it is open'],
            ['no', 'No: a reminder only'],
          ],
        }
      : {
          name: 'relative_days',
          label: kind === 'launch' ? 'Days from release (0 is the release day, -1 the day before)' : 'Days after the release (1 or more)',
          value: x ? x.relative_days : kind === 'launch' ? 0 : null,
          type: 'number',
        },
    { name: 'status', label: 'Status', value: x?.status ?? 'open', type: 'select', options: statuses },
    { name: 'evidence', label: list.result, value: x?.evidence, type: 'textarea' },
    { name: 'waiver_note', label: gate ? 'Reason (only when waived)' : 'Reason (only when left out)', value: x?.waiver_note, type: 'textarea' },
  ]
  const save = async (v: Entered) => {
    const body = {
      title: v.text('title') ?? '',
      ...(gate ? { required: v.text('required') === 'yes' } : { relative_days: v.number('relative_days') }),
      status: v.text('status') as NonNullable<ReleaseCheckIn['status']>,
      evidence: v.text('evidence'),
      waiver_note: v.text('waiver_note'),
    }
    if (x) {
      const path = { p, i: x.id }
      await call('PATCH /api/v1/projects/{p}/release-checks/{i}', { path, body: { ...body, revision: x.revision } })
    } else {
      await call('POST /api/v1/projects/{p}/release-checks', { path: { p }, body: { ...body, kind } })
    }
  }
  const archive = async () => {
    if (!x) return
    const counted = x.blocking ? ' The release gate will no longer check it.' : ''
    const instead = gate ? 'To release without it, waive it with a reason instead.' : 'To leave it out, choose that status and give a reason instead.'
    const answer = await ask({
      title: `Archive “${x.title}”?`,
      text: `Do this for an entry made by mistake.${counted} ${instead} An archived ${list.one} cannot be brought back in the app yet. It stays in backups and exports.`,
      ok: `Archive ${list.one}`,
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/release-checks/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    notify(`Archived “${x.title}”.`)
  }
  return (
    <FormDialog
      title={`${x ? 'Edit' : 'New'} ${list.one}`}
      fields={fields}
      save={save}
      close={close}
      other={x && { label: `Archive ${list.one}`, action: archive }}
    />
  )
}

/** The day of an entry, or why it has none. A day worked out from a month is a guess, and says so. */
function Day({ x }: { x: ReleaseCheckOut }) {
  return (
    <td className="text">
      {x.relative_days === null ? 'Unset' : x.relative_days ? fromRelease(x.relative_days) : 'On release day'}
      {x.due_date && <small>{x.due_date}</small>}
      {x.tentative && (
        <small className="muted">
          Tentative: {x.tentative.earliest} to {x.tentative.latest}
        </small>
      )}
      {x.overdue && <small className="warn">Day passed</small>}
    </td>
  )
}

export function Checklist({ project, kind }: ProjectPage & { kind: CheckKind }) {
  const { notify, reload, run } = useApp()
  const [open, setOpen] = useState<{ check?: ReleaseCheckOut } | null>(null)
  const today = localDay()
  const words = LISTS[kind]
  const gate = kind === 'gate'
  const list = usePages<ReleaseCheckOut>(
    (cursor, signal) => call('GET /api/v1/projects/{p}/release-checks', { path: { p: project.id }, query: { kind, today, cursor }, signal }),
    [project.id, kind, today],
  )
  /** A launch step needs no note, so it can be ticked off with one press. */
  const finish = async (x: ReleaseCheckOut) => {
    await call('PATCH /api/v1/projects/{p}/release-checks/{i}', { path: { p: project.id, i: x.id }, body: { status: 'done', revision: x.revision } })
    await reload()
    notify(`Done: “${x.title}”.`)
  }
  return (
    <section aria-label={words.heading}>
      <h2>{words.heading}</h2>
      {words.intro && <p className="muted">{words.intro}</p>}
      <button type="button" onClick={() => setOpen({})}>
        New {words.one}
      </button>
      {list?.total === 0 && <p>{words.empty}</p>}
      {list && list.items.length > 0 && (
        <Table label={words.table} head={['Change', gate ? 'Check' : kind === 'launch' ? 'Step' : 'Review', gate ? 'Required' : 'Day', 'Status', words.column]}>
          {list.items.map(x => (
            <tr key={x.id}>
              <td className="buttons">
                <button type="button" aria-label={`Edit: ${x.title}`} onClick={() => setOpen({ check: x })}>
                  Edit
                </button>
                {kind === 'launch' && x.status === 'open' && (
                  <button type="button" aria-label={`Done: ${x.title}`} onClick={() => run(() => finish(x))}>
                    Done
                  </button>
                )}
              </td>
              <th scope="row" className="text">
                {x.title}
              </th>
              {gate ? <td>{x.required ? 'Yes' : 'No'}</td> : <Day x={x} />}
              <td className={x.blocking ? 'warn' : undefined}>{!gate && x.status === 'waived' ? 'Left out' : STATUSES[x.status]}</td>
              <td className="text">{x.evidence ?? x.waiver_note}</td>
            </tr>
          ))}
        </Table>
      )}
      {list?.more && (
        <button type="button" onClick={list.more}>
          Show more ({list.items.length} of {list.total} shown)
        </button>
      )}
      {open && <CheckForm project={project} kind={kind} {...(open.check && { check: open.check })} close={() => setOpen(null)} />}
    </section>
  )
}
