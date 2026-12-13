import { call, callAll } from './api'
import { isHidden, type PageName, type ProjectPage, useApp, useLoad } from './app-context'
import { STATUSES as ISSUE_STATUSES } from './issues'
import { GateSummary, ReviewButton } from './milestones'
import { Release } from './release'
import { Checklist } from './release-checks'
import { ChooseGate, gateWarning } from './release-gate'
import { words } from './tasks'

const LISTED = 10

/** One kind of record that holds up the release: the first ones by name, and how many there are. */
function Blocking({ project, title, page, items, total }: ProjectPage & { title: string; page?: PageName; items: string[]; total: number }) {
  const { setPage } = useApp()
  if (!total) return null
  return (
    <article>
      <h3>
        {title}: {total}
      </h3>
      <ul>
        {items.map((x, n) => (
          <li key={n}>{x}</li>
        ))}
      </ul>
      {total > items.length && <p className="muted">and {total - items.length} more</p>}
      {page && !isHidden(page, project) && (
        <button type="button" onClick={() => setPage(page)}>
          Open {page}
        </button>
      )}
    </article>
  )
}

function Gate({ project }: ProjectPage) {
  const d = useLoad(
    async signal => {
      const path = { p: project.id }
      const query = { unresolved: true, limit: LISTED }
      const [milestones, checks, assets, issues, unrated] = await Promise.all([
        callAll('GET /api/v1/projects/{p}/milestones', { path, signal }),
        call('GET /api/v1/projects/{p}/release-checks', { path, query: { blocking: true, limit: LISTED }, signal }),
        call('GET /api/v1/projects/{p}/assets', { path, query, signal }),
        call('GET /api/v1/projects/{p}/issues', { path, query: { ...query, severity: 'critical' }, signal }),
        call('GET /api/v1/projects/{p}/issues', { path, query: { unresolved: true, severity: 'unrated', limit: 1 }, signal }),
      ])
      return { milestones, checks, assets, issues, unrated: unrated.total }
    },
    [project.id],
  )
  if (!d) return null
  const gate = d.milestones.find(g => g.id === project.release_gate_id)
  const open = { assets: d.assets.total, issues: d.issues.total, checks: d.checks.total }
  const warning = gateWarning(project, d.milestones, open)
  return (
    <>
      <section aria-label="Release gate">
        <h2>Release gate</h2>
        {warning && <p className="warn">{warning}</p>}
        {gate ? (
          <article>
            <GateSummary project={project} g={gate} />
            <ReviewButton project={project} g={gate} />
          </article>
        ) : (
          <p>No release gate is chosen. It is the milestone that cannot pass while something below blocks the release.</p>
        )}
        {d.milestones.length ? (
          <ChooseGate project={project} milestones={d.milestones} />
        ) : (
          <p>There are no milestones yet. Add one on the Roadmap, then choose it here.</p>
        )}
      </section>
      <section aria-label="What blocks the release">
        <h2>What blocks the release</h2>
        {!open.assets && !open.issues && !open.checks && (
          <p>Nothing recorded blocks the release. The app knows only what you entered, so this does not prove that the game is ready.</p>
        )}
        <Blocking project={project} title="Required checks still open" items={d.checks.items.map(x => x.title)} total={open.checks} />
        <Blocking
          project={project}
          title="Unresolved critical issues"
          page="Issues"
          items={d.issues.items.map(x => `${x.title} (${ISSUE_STATUSES[x.status]})`)}
          total={open.issues}
        />
        <Blocking
          project={project}
          title="Assets without cleared rights"
          page="Assets"
          items={d.assets.items.map(a => `${a.name} (${words(a.rights_status)})`)}
          total={open.assets}
        />
        {d.unrated > 0 && (
          <p className="warn">Issues without a severity: {d.unrated}. They are not checked until you rate them on the Issues page.</p>
        )}
      </section>
    </>
  )
}

/** The release of the game: its days, its gate, what holds it up, and the lists for before, on and after the day (LC-15b, D-062; LC-15c,
 *  D-063). */
export function ReleasePage({ project }: ProjectPage) {
  return (
    <>
      <Release project={project} />
      <Gate project={project} />
      <Checklist project={project} kind="gate" />
      <Checklist project={project} kind="launch" />
      <Checklist project={project} kind="support" />
    </>
  )
}
