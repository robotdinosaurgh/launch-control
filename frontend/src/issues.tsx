import { useState } from 'react'
import { call, callAll, downloadFile } from './api'
import type { IssueIn, IssueOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { named } from './assets'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { Files } from './files'
import { GithubImport } from './github-import'
import { Table } from './money'
import { usePages } from './paging'
import { words } from './tasks'
import { useSettled } from './tasks-page'

type Severity = IssueOut['severity']
type Status = IssueOut['status']
export const SEVERITIES: Record<Severity, string> = {
  unrated: 'Not rated',
  critical: 'Critical',
  major: 'Major',
  minor: 'Minor',
  trivial: 'Trivial',
}
export const STATUSES: Record<Status, string> = {
  open: 'Open',
  in_progress: 'In progress',
  needs_verification: 'Fixed, not verified',
  verified: 'Verified as fixed',
  will_not_fix: 'Will not be fixed',
  not_a_defect: 'Not a defect',
}

/** Long reports are read in full in the form. */
const short = (text: string | null) => (text && text.length > 200 ? text.slice(0, 200).trimEnd() + '…' : text)

function IssueForm({ project, issue: x, close }: ProjectPage & { issue?: IssueOut; close: () => void }) {
  const { ask, notify } = useApp()
  const p = project.id
  // The lists may arrive after the form opens; until then the form offers the links the issue already has.
  const lists = useLoad(
    async signal => {
      const path = { p }
      const [tasks, originals] = await Promise.all([
        callAll('GET /api/v1/projects/{p}/tasks', { path, query: { sort: 'created' }, signal }),
        callAll('GET /api/v1/projects/{p}/issues', { path, query: { duplicate: false }, signal }),
      ])
      return { tasks, originals: originals.filter(o => o.id !== x?.id) }
    },
    [p],
  )
  const originals = lists?.originals ?? (x?.duplicate_of ? [x.duplicate_of] : [])
  const fields: Field[] = [
    { name: 'title', label: 'Issue (what goes wrong)', value: x?.title },
    {
      name: 'severity',
      label: 'Severity',
      value: x?.severity ?? 'unrated',
      type: 'select',
      options: [
        ['unrated', 'Not rated yet'],
        ['critical', 'Critical: must not be released (crash, lost save, no way to go on)'],
        ['major', 'Major: hurts the game for many players'],
        ['minor', 'Minor: annoying, with a way around it'],
        ['trivial', 'Trivial: hardly noticed'],
      ],
    },
    { name: 'reproduction', label: 'How to reproduce it (steps)', value: x?.reproduction, type: 'textarea' },
    { name: 'expected', label: 'What should happen', value: x?.expected, type: 'textarea' },
    { name: 'actual', label: 'What happens instead', value: x?.actual, type: 'textarea' },
    { name: 'build', label: 'Build it was seen in', value: x?.build },
    {
      name: 'platform',
      label: 'Platform it was seen on',
      value: x?.platform,
      options: project.platforms.map((n): Option => [n, n]),
    },
    {
      name: 'status',
      label: 'Status',
      value: x?.status ?? 'open',
      type: 'select',
      options: [
        ['open', 'Open'],
        ['in_progress', 'In progress'],
        ['needs_verification', 'Fixed, not verified: nobody has checked the fix yet'],
        ['verified', 'Verified as fixed'],
        ['will_not_fix', 'Will not be fixed: it stays in the game and stays unresolved'],
        ['not_a_defect', 'Not a defect: it works as intended, or it never happened'],
      ],
    },
    {
      name: 'verification',
      label: 'Verification (how the fix was checked and in which build, or why it is closed without one)',
      value: x?.verification,
      type: 'textarea',
    },
    {
      name: 'duplicate_id',
      label: 'Duplicate of (only the original is then counted)',
      value: x?.duplicate_id,
      type: 'select',
      options: [['', 'Not a duplicate'], ...originals.map((o): Option => [o.id, `${o.title} (${SEVERITIES[o.severity]}, ${STATUSES[o.status]})`])],
    },
    {
      name: 'task_ids',
      label: 'Linked tasks',
      value: x?.tasks.map(t => t.id) ?? [],
      type: 'multi',
      options: (lists?.tasks ?? x?.tasks ?? []).map((t): Option => [t.id, named(t)]),
    },
  ]
  const save = async (v: Entered) => {
    const body = {
      title: v.text('title') ?? '',
      severity: v.text('severity') as NonNullable<IssueIn['severity']>,
      status: v.text('status') as NonNullable<IssueIn['status']>,
      reproduction: v.text('reproduction'),
      expected: v.text('expected'),
      actual: v.text('actual'),
      build: v.text('build'),
      platform: v.text('platform'),
      verification: v.text('verification'),
      duplicate_id: v.text('duplicate_id'),
      task_ids: v.list('task_ids'),
    }
    if (x) {
      const path = { p, i: x.id }
      await call('PATCH /api/v1/projects/{p}/issues/{i}', { path, body: { ...body, revision: x.revision } })
    } else {
      await call('POST /api/v1/projects/{p}/issues', { path: { p }, body })
    }
  }
  const archive = async () => {
    if (!x) return
    const counted = x.unresolved && x.severity === 'critical' ? ' The release gate will no longer check it.' : ''
    const answer = await ask({
      title: `Archive “${x.title}”?`,
      text: `Do this for an entry made by mistake.${counted} For an issue that is over, choose a status instead; for one reported twice, choose its original. It then stays in the list. An archived issue cannot be brought back in the app yet. It stays in backups and exports.`,
      ok: 'Archive issue',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/issues/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    notify(`Archived “${x.title}”.`)
  }
  return (
    <FormDialog
      title={x ? 'Edit issue' : 'New issue'}
      fields={fields}
      save={save}
      close={close}
      other={x && { label: 'Archive issue', action: archive }}
    />
  )
}

function Evidence({ project, issue, close }: ProjectPage & { issue: IssueOut; close: () => void }) {
  const path = { p: project.id, i: issue.id }
  const x = useLoad(signal => call('GET /api/v1/projects/{p}/issues/{i}', { path, signal }), [project.id, issue.id]) ?? issue
  return (
    <Files
      id="evidence"
      title="Evidence"
      about={x.title}
      noun="evidence"
      empty="No evidence files yet. Attach a screenshot, a crash log or a report."
      list={x.evidence}
      addLabel="Add evidence: PDF, PNG, JPEG, WebP, HEIC or plain text"
      accept=".pdf,.png,.jpg,.jpeg,.webp,.heic,.heif,.txt,.md,.log"
      removeText="It is taken off this issue. The file itself stays in the data folder and in backups."
      add={body => call('POST /api/v1/projects/{p}/issues/{i}/files', { path, body })}
      remove={async f => {
        const query = { revision: f.revision }
        await call('DELETE /api/v1/projects/{p}/issue-files/{i}', { path: { p: project.id, i: f.id }, query })
      }}
      download={f => downloadFile('issue-files', project.id, f)}
      close={close}
    />
  )
}

type Filter = '' | 'unresolved' | 'duplicates' | Status
type Open = { what: 'edit'; issue?: IssueOut } | { what: 'evidence'; issue: IssueOut }

export function Issues({ project }: ProjectPage) {
  const [open, setOpen] = useState<Open | null>(null)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<Filter>('')
  const [severity, setSeverity] = useState<Severity | ''>('')
  const q = useSettled(search)
  const path = { p: project.id }
  const counts = useLoad(
    async signal => {
      const count = async (s: Severity) =>
        (await call('GET /api/v1/projects/{p}/issues', { path, query: { unresolved: true, severity: s, limit: 1 }, signal })).total
      const [critical, unrated] = await Promise.all([count('critical'), count('unrated')])
      return { critical, unrated }
    },
    [project.id],
  )
  const list = usePages<IssueOut>(
    (cursor, signal) => {
      const only =
        filter === 'unresolved' ? { unresolved: true } : filter === 'duplicates' ? { duplicate: true } : { status: filter || undefined }
      const query = { q: q || undefined, severity: severity || undefined, ...only, cursor }
      return call('GET /api/v1/projects/{p}/issues', { path, query, signal })
    },
    [project.id, q, filter, severity],
  )
  const filtered = !!(q || filter || severity)
  const close = () => setOpen(null)
  return (
    <>
      <div className="toolbar">
        <button type="button" onClick={() => setOpen({ what: 'edit' })}>
          New issue
        </button>
        <input
          type="search"
          placeholder="Search issues"
          aria-label="Search issues"
          maxLength={200}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select aria-label="Filter by severity" value={severity} onChange={e => setSeverity(e.target.value as Severity | '')}>
          <option value="">All severities</option>
          {Object.entries(SEVERITIES).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
        <select aria-label="Filter by status" value={filter} onChange={e => setFilter(e.target.value as Filter)}>
          <option value="">All issues</option>
          <option value="unresolved">Unresolved</option>
          <option value="duplicates">Duplicates</option>
          {Object.entries(STATUSES).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
      </div>
      {!!counts?.critical && (
        <p className="warn">Unresolved critical issues: {counts.critical}. Resolve each one before you release.</p>
      )}
      {!!counts?.unrated && <p className="warn">Issues without a severity: {counts.unrated}. Rate each one: the release gate checks only critical issues.</p>}
      <p role="status" className="muted">
        {list && `Showing ${list.items.length} of ${list.total}${filtered ? ' (filtered)' : ''}`}
      </p>
      {list?.total === 0 && !filtered && <p>No issues yet. Record each defect with the steps that show it and the build it was seen in.</p>}
      {list && list.items.length > 0 && (
        <Table label="Issues" head={['Change', 'Issue', 'Severity', 'Status', 'Reproduction', 'Expected and actual', 'Build and platform', 'Linked tasks']}>
          {list.items.map(x => (
            <tr key={x.id}>
              <td className="buttons">
                <button type="button" aria-label={`Edit: ${x.title}`} onClick={() => setOpen({ what: 'edit', issue: x })}>
                  Edit
                </button>
                <button
                  type="button"
                  aria-label={`Evidence (${x.evidence.length}): ${x.title}`}
                  onClick={() => setOpen({ what: 'evidence', issue: x })}
                >
                  Evidence ({x.evidence.length})
                </button>
              </td>
              <th scope="row" className="text">
                {x.title}
                {x.duplicates.length > 0 && <small>Also reported as: {x.duplicates.map(d => d.title).join(', ')}</small>}
              </th>
              <td className="amount">
                <span className={x.unresolved && (x.severity === 'critical' || x.severity === 'unrated') ? 'warn' : undefined}>
                  {SEVERITIES[x.severity]}
                </span>
              </td>
              <td className="text">
                {x.duplicate_of ? (
                  <>
                    Duplicate of “{x.duplicate_of.title}”<small>The original: {STATUSES[x.duplicate_of.status]}</small>
                  </>
                ) : (
                  STATUSES[x.status]
                )}
                {x.verification && <small>{short(x.verification)}</small>}
              </td>
              <td className="text">{short(x.reproduction)}</td>
              <td className="text">
                {x.expected && <small>Expected: {short(x.expected)}</small>}
                {x.actual && <small>Actual: {short(x.actual)}</small>}
              </td>
              <td className="text">
                {x.build}
                {x.platform && <small>{x.platform}</small>}
              </td>
              <td className="text">{x.tasks.map(t => `${named(t)} (${words(t.status)})`).join('\n')}</td>
            </tr>
          ))}
        </Table>
      )}
      {list?.more && (
        <button type="button" onClick={list.more}>
          Show more ({list.items.length} of {list.total} shown)
        </button>
      )}
      <GithubImport project={project} />
      {open?.what === 'edit' && <IssueForm project={project} {...(open.issue && { issue: open.issue })} close={close} />}
      {open?.what === 'evidence' && <Evidence project={project} issue={open.issue} close={close} />}
    </>
  )
}
