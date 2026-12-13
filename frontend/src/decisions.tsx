import { useState } from 'react'
import { call, callAll } from './api'
import type { DecisionOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { named } from './assets'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { Table } from './money'
import { usePages } from './paging'
import { localDay, words } from './tasks'
import { useSettled } from './tasks-page'

type Status = DecisionOut['status']
const STATUSES: Record<Status, string> = { open: 'Open question', decided: 'Decided', superseded: 'Superseded' }

export const revisitText = (n: number) =>
  (n === 1
    ? 'One decision or open question has a revisit date that has passed. Look at it'
    : `${n} decisions or open questions have a revisit date that has passed. Look at each`) +
  ' again, and set a new date or record what you decide now.'

interface FormProps extends ProjectPage {
  /** The decision to edit. */
  decision?: DecisionOut
  /** The decision that a new one replaces. */
  earlier?: DecisionOut
  close: () => void
}

function DecisionForm({ project, decision: d, earlier, close }: FormProps) {
  const { ask, notify } = useApp()
  const p = project.id
  const from = d ?? earlier
  // The lists may arrive after the form opens; until then the form offers the links the decision already has.
  const lists = useLoad(
    async signal => {
      const path = { p }
      const [tasks, milestones] = await Promise.all([
        callAll('GET /api/v1/projects/{p}/tasks', { path, query: { sort: 'created' }, signal }),
        callAll('GET /api/v1/projects/{p}/milestones', { path, signal }),
      ])
      return { tasks, milestones }
    },
    [p],
  )
  const fields: Field[] = [
    { name: 'question', label: 'Question', value: from?.question },
    { name: 'alternatives', label: 'Alternatives (what else was possible)', value: d?.alternatives, type: 'textarea' },
    {
      name: 'decision',
      label: earlier ? 'New decision' : 'Decision (leave it empty while the question is open)',
      value: d?.decision,
      type: 'textarea',
    },
    { name: 'rationale', label: 'Rationale (why)', value: d?.rationale, type: 'textarea' },
    { name: 'evidence', label: 'Evidence (what it is based on)', value: d?.evidence, type: 'textarea' },
    { name: 'decision_date', label: 'Decision date', value: earlier ? localDay() : d?.decision_date, type: 'date' },
    { name: 'revisit_date', label: 'Revisit date (when to look at it again)', value: d?.revisit_date, type: 'date' },
    {
      name: 'milestone_ids',
      label: 'Linked milestones',
      value: from?.milestones.map(m => m.id) ?? [],
      type: 'multi',
      options: (lists?.milestones ?? from?.milestones ?? []).map((m): Option => [m.id, named(m)]),
    },
    {
      name: 'task_ids',
      label: 'Linked tasks',
      value: from?.tasks.map(t => t.id) ?? [],
      type: 'multi',
      options: (lists?.tasks ?? from?.tasks ?? []).map((t): Option => [t.id, named(t)]),
    },
  ]
  const save = async (v: Entered) => {
    const body = {
      question: v.text('question') ?? '',
      alternatives: v.text('alternatives'),
      decision: v.text('decision'),
      rationale: v.text('rationale'),
      evidence: v.text('evidence'),
      decision_date: v.text('decision_date'),
      revisit_date: v.text('revisit_date'),
      milestone_ids: v.list('milestone_ids'),
      task_ids: v.list('task_ids'),
    }
    if (d) {
      const path = { p, i: d.id }
      await call('PATCH /api/v1/projects/{p}/decisions/{i}', { path, body: { ...body, revision: d.revision } })
    } else {
      const replaced = earlier && { supersedes_id: earlier.id, supersedes_revision: earlier.revision }
      await call('POST /api/v1/projects/{p}/decisions', { path: { p }, body: { ...body, ...replaced } })
      if (earlier) notify(`Superseded “${earlier.question}”. The earlier decision stays in the list.`)
    }
  }
  const archive = async () => {
    if (!d) return
    const back = d.supersedes ? ' The decision it superseded becomes the current one again.' : ''
    const answer = await ask({
      title: `Archive “${d.question}”?`,
      text: `Do this for an entry made by mistake. If you decided something else, use Supersede instead: both decisions then stay in the list.${back} An archived decision cannot be brought back in the app yet. It stays in backups and exports.`,
      ok: 'Archive decision',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/decisions/{i}', { path: { p, i: d.id }, query: { revision: d.revision } })
    notify(`Archived “${d.question}”.`)
  }
  return (
    <FormDialog
      title={d ? 'Edit decision' : earlier ? 'Supersede: ' + earlier.question : 'New decision'}
      fields={fields}
      save={save}
      close={close}
      other={d && { label: 'Archive decision', action: archive }}
    />
  )
}

/** The decision before or after this one, in words. Its question is named only when it was asked differently. */
const near = (d: NonNullable<DecisionOut['supersedes']>, question: string) =>
  `${d.question === question ? '' : d.question + ' '}${d.decision ?? ''}${d.decision_date ? ` (${d.decision_date})` : ''}`

type Filter = '' | 'overdue' | Status

export function Decisions({ project }: ProjectPage) {
  const [open, setOpen] = useState<{ decision?: DecisionOut; earlier?: DecisionOut } | null>(null)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<Filter>('')
  const q = useSettled(search)
  const path = { p: project.id }
  const today = localDay()
  const late = useLoad(
    signal =>
      call('GET /api/v1/projects/{p}/decisions', { path, query: { revisit_overdue: true, today, limit: 1 }, signal }),
    [project.id],
  )
  const list = usePages<DecisionOut>(
    (cursor, signal) => {
      const only = filter === 'overdue' ? { revisit_overdue: true } : { status: filter || undefined }
      return call('GET /api/v1/projects/{p}/decisions', {
        path,
        query: { q: q || undefined, ...only, today, cursor },
        signal,
      })
    },
    [project.id, q, filter],
  )
  return (
    <>
      <div className="toolbar">
        <button type="button" onClick={() => setOpen({})}>
          New decision
        </button>
        <input
          type="search"
          placeholder="Search decisions"
          aria-label="Search decisions"
          maxLength={200}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select aria-label="Filter decisions" value={filter} onChange={e => setFilter(e.target.value as Filter)}>
          <option value="">All decisions</option>
          <option value="open">Open questions</option>
          <option value="decided">Decided</option>
          <option value="superseded">Superseded</option>
          <option value="overdue">Revisit date passed</option>
        </select>
      </div>
      {!!late?.total && <p className="warn">{revisitText(late.total)}</p>}
      <p role="status" className="muted">
        {list && `Showing ${list.items.length} of ${list.total}${q || filter ? ' (filtered)' : ''}`}
      </p>
      {list?.total === 0 && !q && !filter && (
        <p>No decisions yet. Write down a question that matters, what you decided and why, so you can look it up later.</p>
      )}
      {list && list.items.length > 0 && (
        <>
          <p className="muted">
            Edit corrects an entry. If you decided something else, use Supersede: the earlier decision stays as it was.
          </p>
          <Table
            label="Decisions"
            head={['Change', 'Question', 'Status', 'Decision', 'Dates', 'Rationale', 'Alternatives', 'Evidence', 'Linked milestones and tasks']}
          >
            {list.items.map(d => (
              <tr key={d.id}>
                <td className="buttons">
                  {d.status !== 'superseded' && (
                    <button type="button" aria-label={`Edit: ${d.question}`} onClick={() => setOpen({ decision: d })}>
                      Edit
                    </button>
                  )}
                  {d.status === 'decided' && (
                    <button type="button" aria-label={`Supersede: ${d.question}`} onClick={() => setOpen({ earlier: d })}>
                      Supersede
                    </button>
                  )}
                </td>
                <th scope="row" className="text">
                  {d.question}
                </th>
                <td className="text">
                  {STATUSES[d.status]}
                  {d.superseded_by && <small>By: {near(d.superseded_by, d.question)}</small>}
                  {d.supersedes && <small>Supersedes: {near(d.supersedes, d.question)}</small>}
                </td>
                <td className="text">{d.decision}</td>
                <td className="amount">
                  {d.decision_date}
                  {d.revisit_date && <small>Revisit {d.revisit_date}</small>}
                  {d.revisit_overdue && <small className="warn">Passed</small>}
                </td>
                <td className="text">{d.rationale}</td>
                <td className="text">{d.alternatives}</td>
                <td className="text">{d.evidence}</td>
                <td className="text">
                  {[...d.milestones, ...d.tasks].map(x => `${named(x)} (${words(x.status)})`).join('\n')}
                </td>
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
      {open && <DecisionForm project={project} {...open} close={() => setOpen(null)} />}
    </>
  )
}
