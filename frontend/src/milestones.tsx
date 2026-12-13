import { useState } from 'react'
import { call, callAll } from './api'
import type { AssetOut, IssueOut, MilestoneOut, ReleaseCheckOut, ReviewIn } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { type Entered, type Field, FormDialog } from './dialogs'
import { RecurringTasks } from './recurring'
import { Release } from './release'
import { assetList, issueList, issueReasonLabel, reasonLabel, ReleaseGate, waivedList } from './release-gate'
import { choices, fromRelease, words } from './tasks'

const named = (g: MilestoneOut) => `${g.external_id ?? ''} ${g.title}`.trim()

export function GateSummary({ project, g }: ProjectPage & { g: MilestoneOut }) {
  const state = [
    g.id === project.release_gate_id ? 'release gate' : '',
    words(g.status),
    g.target_month
      ? 'target ' + (g.target_date ?? g.target_month)
      : g.tentative
        ? `target between ${g.tentative.earliest} and ${g.tentative.latest} (tentative)`
        : 'unscheduled',
    g.relative_days === null ? '' : fromRelease(g.relative_days),
    g.actual_date ? 'passed ' + g.actual_date : '',
  ]
  return (
    <>
      <h3>{named(g)}</h3>
      <small>{state.filter(Boolean).join(' · ')}</small>
      <p>{g.acceptance_criteria || 'No acceptance criteria yet'}</p>
      <p className={g.evidence ? '' : 'muted'}>{g.evidence ? 'Evidence: ' + g.evidence : 'No evidence recorded'}</p>
      {g.review_note && <p>Last review: {g.review_note}</p>}
    </>
  )
}

const GATE_STATES = ['pending', 'ready_for_review', 'passed', 'deferred', 'failed'] as const

/** GA-7: a gate changes state only through a recorded review; every decision needs a note. */
export function ReviewButton({ project, g }: ProjectPage & { g: MilestoneOut }) {
  const { notify, run } = useApp()
  const [open, setOpen] = useState(false)
  // The release gate only: what has to be cleared or resolved, or accepted with a reason, before it passes.
  const [assets, setAssets] = useState<AssetOut[]>([])
  const [issues, setIssues] = useState<IssueOut[]>([])
  const [checks, setChecks] = useState<ReleaseCheckOut[]>([])
  const start = async () => {
    const path = { p: project.id }
    if (g.id === project.release_gate_id) {
      const [a, x, k] = await Promise.all([
        callAll('GET /api/v1/projects/{p}/assets', { path, query: { unresolved: true } }),
        callAll('GET /api/v1/projects/{p}/issues', { path, query: { unresolved: true, severity: 'critical' } }),
        callAll('GET /api/v1/projects/{p}/release-checks', { path, query: { blocking: true } }),
      ])
      setAssets(a)
      setIssues(x)
      setChecks(k)
    } else {
      setAssets([])
      setIssues([])
      setChecks([])
    }
    setOpen(true)
  }
  const fields: Field[] = [
    { name: 'decision', label: 'Decision', value: g.status, type: 'select', options: choices(GATE_STATES) },
    {
      name: 'evidence',
      label: 'Evidence (required to pass; blank keeps the current evidence)',
      value: g.evidence,
      type: 'textarea',
    },
    { name: 'review_note', label: 'Review note (why this decision)', type: 'textarea' },
  ]
  if (assets.length) fields.push({ name: 'asset_reason', label: reasonLabel(assets), type: 'textarea' })
  if (issues.length) fields.push({ name: 'issue_reason', label: issueReasonLabel(issues), type: 'textarea' })
  const save = async (v: Entered) => {
    const r = await call('POST /api/v1/projects/{p}/milestones/{i}/review', {
      path: { p: project.id, i: g.id },
      body: {
        decision: v.text('decision') as ReviewIn['decision'],
        evidence: v.text('evidence'),
        review_note: v.text('review_note') ?? '',
        asset_reason: v.text('asset_reason'),
        accepted_assets: Object.fromEntries(assets.map(a => [a.id, a.revision])),
        issue_reason: v.text('issue_reason'),
        accepted_issues: Object.fromEntries(issues.map(x => [x.id, x.revision])),
        revision: g.revision,
      },
    })
    if (r.new_target_date !== undefined) {
      notify(`The release day changed after “${g.title}” passed; its target is now ${r.new_target_date ?? 'not set'}.`)
    }
  }
  return (
    <>
      <button type="button" aria-label={`Review: ${named(g)}`} onClick={() => run(start)}>
        Review
      </button>
      {open && (
        <FormDialog
          title={'Review: ' + g.title}
          fields={fields}
          save={save}
          close={() => setOpen(false)}
          intro={
            checks.length > 0 && (
              <p className="warn">
                This gate cannot pass yet. Required checks still open on the Release page: {checks.map(x => x.title).join(', ')}.
              </p>
            )
          }
        />
      )}
    </>
  )
}

export function MilestoneForm({ project, g, close }: ProjectPage & { g?: MilestoneOut; close: () => void }) {
  const fields: Field[] = [
    { name: 'title', label: 'Title', value: g?.title },
    { name: 'acceptance_criteria', label: 'Acceptance criteria', value: g?.acceptance_criteria, type: 'textarea' },
    { name: 'target_month', label: 'Target month', value: g?.target_month, type: 'month' },
    { name: 'target_date', label: 'Target day (optional; it sets the month)', value: g?.target_date, type: 'date' },
    {
      name: 'relative_days',
      label: 'Days from release (negative is before it; sets the target day)',
      value: g?.relative_days,
      type: 'number',
    },
  ]
  const save = async (v: Entered) => {
    const day = v.text('target_date')
    const days = v.number('relative_days')
    const month = v.text('target_month')
    // As in the task form: a target that was counted from the release is the server's to work out again.
    const counted =
      !!g && g.relative_days !== null && days !== null && day === g.target_date && month === g.target_month
    const body = {
      title: v.text('title') ?? '',
      acceptance_criteria: v.text('acceptance_criteria') ?? '',
      ...(!counted && { target_month: day ? day.slice(0, 7) : month, target_date: day }),
      relative_days: days,
    }
    if (g) {
      const path = { p: project.id, i: g.id }
      await call('PATCH /api/v1/projects/{p}/milestones/{i}', { path, body: { ...body, revision: g.revision } })
    } else {
      await call('POST /api/v1/projects/{p}/milestones', { path: { p: project.id }, body })
    }
  }
  return <FormDialog title={g ? 'Edit milestone' : 'New milestone'} fields={fields} save={save} close={close} />
}

function History({ project, g }: ProjectPage & { g: MilestoneOut }) {
  const reviews = useLoad(
    signal =>
      callAll('GET /api/v1/projects/{p}/milestones/{i}/reviews', { path: { p: project.id, i: g.id }, signal }),
    [project.id, g.id],
  )
  if (!reviews) return null
  if (!reviews.length) return <p>No reviews recorded yet.</p>
  return (
    <ol>
      {reviews.map((r, i) => (
        <li key={reviews.length - i}>
          <strong>
            {r.at.slice(0, 10)}: {words(r.previous_status)} → {words(r.status)}
          </strong>
          <p>Note: {r.review_note}</p>
          {r.evidence && <p>Evidence: {r.evidence}</p>}
          {r.asset_reason && (
            <>
              <p>Passed without cleared rights for: {assetList(r.unresolved_assets ?? [])}</p>
              <p>Reason: {r.asset_reason}</p>
            </>
          )}
          {r.issue_reason && (
            <>
              <p>Passed with unresolved critical issues: {issueList(r.critical_issues ?? [])}</p>
              <p>Reason: {r.issue_reason}</p>
            </>
          )}
          {!!r.waived_checks?.length && <p>Passed with waived release checks: {waivedList(r.waived_checks)}</p>}
        </li>
      ))}
    </ol>
  )
}

function Milestone({ project, g }: ProjectPage & { g: MilestoneOut }) {
  const [editing, setEditing] = useState(false)
  const [history, setHistory] = useState(false)
  return (
    <article>
      <GateSummary project={project} g={g} />
      <ReviewButton project={project} g={g} />
      <button type="button" aria-label={`Edit: ${named(g)}`} onClick={() => setEditing(true)}>
        Edit
      </button>
      <div>{history && <History project={project} g={g} />}</div>
      <button type="button" aria-label={`History: ${named(g)}`} onClick={() => setHistory(true)}>
        History
      </button>
      {editing && <MilestoneForm project={project} g={g} close={() => setEditing(false)} />}
    </article>
  )
}

export function Roadmap({ project }: ProjectPage) {
  const [adding, setAdding] = useState(false)
  const plan = useLoad(
    async signal => {
      const o = { path: { p: project.id }, signal }
      const [milestones, months] = await Promise.all([
        callAll('GET /api/v1/projects/{p}/milestones', o),
        callAll('GET /api/v1/projects/{p}/months', o),
      ])
      return { milestones, months }
    },
    [project.id],
  )
  return (
    <>
      <Release project={project} />
      {plan && <ReleaseGate project={project} milestones={plan.milestones} />}
      <h2>Milestones</h2>
      <button type="button" onClick={() => setAdding(true)}>
        New milestone
      </button>
      {plan && (
        <>
          {plan.milestones.map(g => (
            <Milestone key={g.id} project={project} g={g} />
          ))}
          <h2>Monthly objectives</h2>
          {plan.months.map(m => (
            <article key={m.id}>
              <h3>
                {m.month} · {m.phase}
              </h3>
              <p>{m.objective}</p>
            </article>
          ))}
          <RecurringTasks project={project} />
        </>
      )}
      {adding && <MilestoneForm project={project} close={() => setAdding(false)} />}
    </>
  )
}
