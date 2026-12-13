import { useState } from 'react'
import { call, callAll } from './api'
import type { RiskIn, RiskOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { Table } from './money'
import { usePages } from './paging'
import { localDay, words } from './tasks'
import { useSettled } from './tasks-page'

type Status = RiskOut['status']
const STATUSES: Record<Status, string> = {
  open: 'Open',
  mitigating: 'Mitigating',
  accepted: 'Accepted',
  resolved: 'Resolved',
}
const degrees = (low: string, high: string): Option[] => [
  ['', 'Not known'],
  ['1', `1 (${low})`],
  ['2', '2'],
  ['3', '3'],
  ['4', '4'],
  ['5', `5 (${high})`],
]
const named = (t: { external_id: string | null; title: string }) => [t.external_id, t.title].filter(Boolean).join(' ')

export const overdueText = (n: number) =>
  (n === 1 ? 'One risk has a review date that has passed. Look at it' : `${n} risks have a review date that has passed. Look at each`) +
  ' again, and set a new date or resolve it.'

function RiskForm({ project, risk: r, close }: ProjectPage & { risk?: RiskOut; close: () => void }) {
  const { ask, notify } = useApp()
  const p = project.id
  // The list may arrive after the form opens; until then the form offers the links the risk already has.
  const tasks = useLoad(
    signal => callAll('GET /api/v1/projects/{p}/tasks', { path: { p }, query: { sort: 'created' }, signal }),
    [p],
  )
  const fields: Field[] = [
    { name: 'title', label: 'Risk (what could go wrong)', value: r?.title },
    {
      name: 'likelihood',
      label: 'Likelihood',
      value: r?.likelihood,
      type: 'select',
      options: degrees('very unlikely', 'almost certain'),
    },
    { name: 'impact', label: 'Impact', value: r?.impact, type: 'select', options: degrees('minor', 'ends the project') },
    { name: 'rationale', label: 'Rationale (why this likelihood and impact)', value: r?.rationale, type: 'textarea' },
    { name: 'mitigation', label: 'Mitigation (what you do about it)', value: r?.mitigation, type: 'textarea' },
    { name: 'trigger', label: 'Trigger (the sign that it is happening)', value: r?.trigger, type: 'textarea' },
    { name: 'owner', label: 'Owner (who watches it)', value: r?.owner },
    { name: 'review_date', label: 'Review date (when to look at it again)', value: r?.review_date, type: 'date' },
    {
      name: 'status',
      label: 'Status',
      value: r?.status ?? 'open',
      type: 'select',
      options: [
        ['open', 'Open'],
        ['mitigating', 'Mitigating: work on it is under way'],
        ['accepted', 'Accepted: we live with it'],
        ['resolved', 'Resolved: it is over'],
      ],
    },
    {
      name: 'task_ids',
      label: 'Linked tasks',
      value: r?.tasks.map(t => t.id) ?? [],
      type: 'multi',
      options: (tasks ?? r?.tasks ?? []).map((t): Option => [t.id, named(t)]),
    },
  ]
  const save = async (v: Entered) => {
    const body = {
      title: v.text('title') ?? '',
      likelihood: v.number('likelihood'),
      impact: v.number('impact'),
      rationale: v.text('rationale'),
      mitigation: v.text('mitigation'),
      trigger: v.text('trigger'),
      owner: v.text('owner'),
      review_date: v.text('review_date'),
      status: v.text('status') as NonNullable<RiskIn['status']>,
      task_ids: v.list('task_ids'),
    }
    if (r) {
      const path = { p, i: r.id }
      await call('PATCH /api/v1/projects/{p}/risks/{i}', { path, body: { ...body, revision: r.revision } })
    } else {
      await call('POST /api/v1/projects/{p}/risks', { path: { p }, body })
    }
  }
  const archive = async () => {
    if (!r) return
    const answer = await ask({
      title: `Archive “${r.title}”?`,
      text: 'Do this for an entry made by mistake. For a risk that is over, choose the status Resolved instead: it then stays in the list. An archived risk cannot be brought back in the app yet. It stays in backups and exports.',
      ok: 'Archive risk',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/risks/{i}', { path: { p, i: r.id }, query: { revision: r.revision } })
    notify(`Archived “${r.title}”.`)
  }
  return (
    <FormDialog
      title={r ? 'Edit risk' : 'New risk'}
      fields={fields}
      save={save}
      close={close}
      other={r && { label: 'Archive risk', action: archive }}
    />
  )
}

type Filter = '' | 'unresolved' | 'overdue' | Status

export function Risks({ project }: ProjectPage) {
  const [open, setOpen] = useState<{ risk?: RiskOut } | null>(null)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<Filter>('')
  const q = useSettled(search)
  const path = { p: project.id }
  const today = localDay()
  const late = useLoad(
    signal => call('GET /api/v1/projects/{p}/risks', { path, query: { review_overdue: true, today, limit: 1 }, signal }),
    [project.id],
  )
  const list = usePages<RiskOut>(
    (cursor, signal) => {
      const only =
        filter === 'unresolved' ? { unresolved: true } : filter === 'overdue' ? { review_overdue: true } : { status: filter || undefined }
      return call('GET /api/v1/projects/{p}/risks', { path, query: { q: q || undefined, ...only, today, cursor }, signal })
    },
    [project.id, q, filter],
  )
  return (
    <>
      <div className="toolbar">
        <button type="button" onClick={() => setOpen({})}>
          New risk
        </button>
        <input
          type="search"
          placeholder="Search risks"
          aria-label="Search risks"
          maxLength={200}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select aria-label="Filter risks" value={filter} onChange={e => setFilter(e.target.value as Filter)}>
          <option value="">All risks</option>
          <option value="unresolved">Unresolved</option>
          <option value="overdue">Review date passed</option>
          {Object.entries(STATUSES).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
      </div>
      {!!late?.total && <p className="warn">{overdueText(late.total)}</p>}
      <p role="status" className="muted">
        {list && `Showing ${list.items.length} of ${list.total}${q || filter ? ' (filtered)' : ''}`}
      </p>
      {list?.total === 0 && !q && !filter && (
        <p>No risks yet. List what could delay, damage or end the project, and what you do about it.</p>
      )}
      {list && list.items.length > 0 && (
        <>
          <p className="muted">Score is likelihood times impact, from 1 to 25. Unresolved risks come first, the highest score on top.</p>
          <Table label="Risks" head={['Change', 'Risk', 'Score', 'Status', 'Mitigation', 'Trigger', 'Owner', 'Review date', 'Linked tasks']}>
            {list.items.map(r => (
              <tr key={r.id}>
                <td className="buttons">
                  <button type="button" aria-label={`Edit: ${r.title}`} onClick={() => setOpen({ risk: r })}>
                    Edit
                  </button>
                </td>
                <th scope="row" className="text">
                  {r.title}
                  {r.rationale && <small>{r.rationale}</small>}
                </th>
                <td className="amount">
                  {r.score ?? <span className="warn">Not scored</span>}
                  <small>
                    {r.likelihood ?? '?'} × {r.impact ?? '?'}
                  </small>
                </td>
                <td>{STATUSES[r.status]}</td>
                <td className="text">{r.mitigation}</td>
                <td className="text">{r.trigger}</td>
                <td className="text">{r.owner}</td>
                <td className="amount">
                  {r.review_date}
                  {r.review_overdue && <small className="warn">Passed</small>}
                </td>
                <td className="text">{r.tasks.map(t => `${named(t)} (${words(t.status)})`).join('\n')}</td>
              </tr>
            ))}
          </Table>
        </>
      )}
      {list?.more && (
        <button type="button" onClick={list.more}>
          Show more ({list.items.length} of {list.total} shown)
        </button>
      )}
      {open && <RiskForm project={project} {...(open.risk && { risk: open.risk })} close={() => setOpen(null)} />}
    </>
  )
}
