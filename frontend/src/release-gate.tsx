import { useState } from 'react'
import { call } from './api'
import type { MilestoneOut, ProjectOut } from './api-types'
import { type ProjectPage, useLoad } from './app-context'
import { type Entered, FormDialog } from './dialogs'
import { words } from './tasks'

const LISTED = 15

const count = (n: number, one: string) => (n === 1 ? `one ${one}` : `${n} ${one}s`)

/** How many records the release gate does not accept without a reason. */
export interface OpenRecords {
  /** Assets without cleared rights (D-047). */
  assets: number
  /** Unresolved critical issues (D-055). */
  issues: number
  /** Required release checks that are still open (D-062). They are refused even with a reason: each has its own waiver. */
  checks: number
}
const openText = ({ assets, issues, checks }: OpenRecords) =>
  [
    assets && `${count(assets, 'asset')} without cleared rights`,
    issues && count(issues, 'unresolved critical issue'),
    checks && count(checks, 'open required check'),
  ]
    .filter((x): x is string => !!x)
    .join(', ')
    .replace(/, ([^,]*)$/, ' and $1')

const listed = (names: string[], page: string, shown: number) =>
  names.slice(0, shown).join(', ') + (names.length > shown ? ` and ${names.length - shown} more (see the ${page} page)` : '')

type Asset = { name: string; rights_status: string }
type Issue = { title: string; status: string }
export const assetList = (assets: readonly Asset[], shown = assets.length) =>
  listed(assets.map(a => `${a.name} (${words(a.rights_status)})`), 'Assets', shown)
export const issueList = (issues: readonly Issue[], shown = issues.length) =>
  listed(issues.map(x => `${x.title} (${words(x.status)})`), 'Issues', shown)

export const waivedList = (checks: readonly { title: string; waiver_note: string }[]) =>
  checks.map(x => `${x.title} (${x.waiver_note})`).join(', ')

export const reasonLabel = (assets: readonly Asset[]) =>
  `Reason to pass without cleared rights (only to pass) for ${count(assets.length, 'asset')}: ${assetList(assets, LISTED)}`
export const issueReasonLabel = (issues: readonly Issue[]) =>
  `Reason to pass (only to pass) with ${count(issues.length, 'unresolved critical issue')}: ${issueList(issues, LISTED)}`

/** What the user must know about the release gate and the records it checks, or ''. */
export function gateWarning(project: ProjectOut, milestones: MilestoneOut[], open: OpenRecords) {
  const found = openText(open)
  if (!found) return ''
  const gate = milestones.find(g => g.id === project.release_gate_id)
  if (!gate) return `No release gate is chosen, so nothing checks ${found}. Choose one on the Roadmap.`
  return gate.status === 'passed' ? `The release gate “${gate.title}” is passed, with ${found} now.` : ''
}

function GateForm({ project: p, milestones, close }: ProjectPage & { milestones: MilestoneOut[]; close: () => void }) {
  const save = async (v: Entered) => {
    await call('PATCH /api/v1/projects/{p}', {
      path: { p: p.id },
      body: { release_gate_id: v.text('release_gate_id'), revision: p.revision },
    })
  }
  return (
    <FormDialog
      title="Release gate"
      fields={[
        {
          name: 'release_gate_id',
          label: 'The milestone that checks the rights of assets, critical issues and the release checklist before it can pass',
          value: p.release_gate_id,
          type: 'select',
          options: [['', 'None'], ...milestones.map(g => [g.id, g.title] as const)],
        },
      ]}
      save={save}
      close={close}
    />
  )
}

export function ChooseGate({ project: p, milestones }: ProjectPage & { milestones: MilestoneOut[] }) {
  const [editing, setEditing] = useState(false)
  return (
    <>
      <button type="button" onClick={() => setEditing(true)}>
        {milestones.some(g => g.id === p.release_gate_id) ? 'Change release gate' : 'Choose release gate'}
      </button>
      {editing && <GateForm project={p} milestones={milestones} close={() => setEditing(false)} />}
    </>
  )
}

/** The release gate on the Roadmap. The Release page lists what it checks. */
export function ReleaseGate({ project: p, milestones }: ProjectPage & { milestones: MilestoneOut[] }) {
  const open = useLoad(
    async signal => {
      const path = { p: p.id }
      const query = { unresolved: true, limit: 1 }
      const [assets, issues, unrated, checks] = await Promise.all([
        call('GET /api/v1/projects/{p}/assets', { path, query, signal }),
        call('GET /api/v1/projects/{p}/issues', { path, query: { ...query, severity: 'critical' }, signal }),
        call('GET /api/v1/projects/{p}/issues', { path, query: { ...query, severity: 'unrated' }, signal }),
        call('GET /api/v1/projects/{p}/release-checks', { path, query: { blocking: true, limit: 1 }, signal }),
      ])
      return { assets: assets.total, issues: issues.total, unrated: unrated.total, checks: checks.total }
    },
    [p.id],
  )
  const gate = milestones.find(g => g.id === p.release_gate_id)
  const warning = open ? gateWarning(p, milestones, open) : ''
  return (
    <section id="releasegate" aria-label="Release gate">
      <h2>Release gate</h2>
      <p>
        {gate
          ? `“${gate.title}” checks the rights of assets, critical issues and the release checklist before it can pass.`
          : 'No release gate is chosen.'}
      </p>
      {warning && <p className="warn">{warning}</p>}
      {gate && !warning && !!open?.assets && (
        <p>Without cleared rights now: {count(open.assets, 'asset')}. Until they are cleared, passing needs a reason.</p>
      )}
      {gate && !warning && !!open?.issues && (
        <p>Still in the game: {count(open.issues, 'unresolved critical issue')}. Until they are resolved, passing needs a reason.</p>
      )}
      {gate && !warning && !!open?.checks && (
        <p>Still open: {count(open.checks, 'required check')}. The gate does not pass until each is done or waived on the Release page.</p>
      )}
      {!!open?.unrated && (
        <p>Not checked: {count(open.unrated, 'issue')} without a severity. Rate them on the Issues page.</p>
      )}
      <ChooseGate project={p} milestones={milestones} />
    </section>
  )
}
