import { useEffect, useState } from 'react'
import { call, callAll, downloadExport, downloadProjectFile } from './api'
import type { ProjectOut, TemplateOut } from './api-types'
import { money } from './money'
import { isHidden, MODULES, type ProjectPage, useApp, useLoad } from './app-context'
import { followUpText } from './creators'
import { revisitText } from './decisions'
import { Cancelled, type Entered, type Field, FormDialog } from './dialogs'
import { ComingUp, overdueText as latePosts } from './marketing'
import { GateSummary, ReviewButton } from './milestones'
import { impactText, planPassed, planPassedText } from './release'
import { overdueChecks } from './release-checks'
import { gateWarning } from './release-gate'
import { overdueText } from './risks'
import { localDay, TaskCards } from './tasks'
import { TimerNote } from './time'
import { LatestReview } from './weekly'
import { attached } from './workspace'

const lines = (text: string | null) => (text ?? '').split('\n').flatMap(x => x.trim() || [])

export function ProjectForm({ project, close }: { project?: ProjectOut; close: () => void }) {
  const { ask, notify } = useApp()
  // A new project can start from a template (LC-19a). The form opens once the list is here; without it, blank only.
  const [templates, setTemplates] = useState<TemplateOut[] | null>(project ? [] : null)
  useEffect(() => {
    if (project) return
    const c = new AbortController()
    call('GET /api/v1/templates', { signal: c.signal }).then(
      r => setTemplates(r.items),
      (e: unknown) => {
        if (c.signal.aborted) return
        notify(e)
        setTemplates([])
      },
    )
    return () => c.abort()
  }, [project, notify])
  if (!templates) return null
  const month = 'month' as const
  const fields: Field[] = [
    { name: 'name', label: 'Project name', value: project?.name },
    { name: 'studio', label: 'Studio', value: project?.studio },
    { name: 'engine', label: 'Engine', value: project?.engine },
    {
      name: 'preferred_release_month',
      label: 'Preferred release month',
      value: project?.preferred_release_month,
      type: month,
    },
  ]
  if (!project && templates.length)
    fields.push({
      name: 'template',
      label: 'Start from',
      type: 'select',
      value: '',
      options: [['', 'A blank project'], ...templates.map(t => [t.id, `Template: ${t.name}`] as const)],
    })
  if (project) {
    fields.push(
      { name: 'release_start_month', label: 'Release window: first month', value: project.release_start_month, type: month },
      { name: 'release_end_month', label: 'Release window: last month', value: project.release_end_month, type: month },
      { name: 'stage', label: 'Stage (for example Prototype or Alpha)', value: project.stage },
      { name: 'platforms', label: 'Platforms (one per line)', value: project.platforms.join('\n'), type: 'textarea' },
      { name: 'team_size', label: 'Team size', value: project.team_size, type: 'number' },
      { name: 'currency', label: 'Currency (3-letter code, for example USD)', value: project.currency },
      { name: 'north_star', label: 'North star (what this game must achieve)', value: project.north_star, type: 'textarea' },
      {
        name: 'hidden_modules',
        label: 'Hide pages this project does not use (their data is kept)',
        value: project.hidden_modules,
        type: 'checks',
        options: MODULES.map(m => [m.module, m.page]),
      },
    )
  }
  const save = async (v: Entered) => {
    const body = {
      name: v.text('name') ?? '',
      studio: v.text('studio'),
      engine: v.text('engine'),
      preferred_release_month: v.text('preferred_release_month'),
    }
    if (!project) {
      const template = v.text('template')
      if (template) return (await call('POST /api/v1/templates/{t}/projects', { path: { t: template }, body })).id
      return (await call('POST /api/v1/projects', { body })).id // opened after the form closes
    }
    const hidden = v.list('hidden_modules')
    if (body.preferred_release_month !== project.preferred_release_month) {
      // Dates counted from a preferred month are tentative, but they move too: show them first (spec §3).
      const found = await call('POST /api/v1/projects/{p}/rebaseline/preview', {
        path: { p: project.id },
        body: { preferred_release_month: body.preferred_release_month },
      })
      const question = { title: 'Change the preferred release month?', text: impactText(found), ok: 'Change month' }
      if (found.total && (await ask(question)) === null) throw new Cancelled()
    }
    await call('PATCH /api/v1/projects/{p}', {
      path: { p: project.id },
      body: {
        ...body,
        release_start_month: v.text('release_start_month'),
        release_end_month: v.text('release_end_month'),
        stage: v.text('stage'),
        platforms: lines(v.text('platforms')),
        team_size: v.number('team_size'),
        currency: (v.text('currency') ?? '').trim().toUpperCase(),
        north_star: v.text('north_star'),
        hidden_modules: MODULES.map(m => m.module).filter(m => hidden.includes(m)),
        revision: project.revision,
      },
    })
  }
  const intro =
    !project && templates.length ? (
      <ul className="muted">
        {templates.map(t => (
          <li key={t.id}>
            <strong>{t.name}:</strong> {t.description}
          </li>
        ))}
      </ul>
    ) : undefined
  return (
    <FormDialog title={project ? 'Edit project' : 'New project'} fields={fields} save={save} close={close} intro={intro} />
  )
}

function ExportButton({ id, label, of }: { id: string; label: string; of?: string }) {
  const { ask, run, notify } = useApp()
  const save = async () => {
    const kind = await ask({
      title: 'Export this project',
      text: 'The file has every record of the project: archived ones, the audit history, and what you noted about creators and testers. It is not encrypted, so think about who gets it.',
      ok: 'Export',
      input: {
        label: 'What to save',
        type: 'select',
        value: 'files',
        options: [
          ['files', 'Project file with attached files'],
          ['records', 'Project file without attached files'],
          ['json', 'Readable JSON (cannot be imported)'],
        ],
      },
    })
    if (kind === null) return
    notify('Preparing the file…')
    const where = '(in your downloads folder)'
    if (kind === 'json') return notify(`Export saved as ${await downloadExport(id)} ${where}. Attached files are not in it.`)
    const done = await downloadProjectFile(id, kind === 'files')
    const left =
      kind === 'records'
        ? ' Attached files are not in it.'
        : done.missing
          ? ` Not in it: ${attached(done.missing)}, missing or damaged in the data folder.`
          : ''
    notify(`Export saved as ${done.name} ${where}${done.files ? `, with ${attached(done.files)}` : ''}.${left}`)
  }
  return (
    <button type="button" aria-label={of && `${label}: ${of}`} onClick={() => run(save)}>
      {label}
    </button>
  )
}

export function Overview({ project: p }: ProjectPage) {
  const { ask, notify, reload, run, setPage } = useApp()
  const [editing, setEditing] = useState(false)
  // One load, so every figure on the page belongs together. The server orders and counts (D-036).
  const d = useLoad(
    async signal => {
      const path = { p: p.id }
      const tasks = (query: { status?: 'done'; open?: boolean; blocked?: boolean; limit: number }) =>
        call('GET /api/v1/projects/{p}/tasks', { path, query: { ...query, today: localDay() }, signal })
      const [all, done, ready, stuck, milestones, budget, assets, risks, late, revisit, reviews, unposted, posts, campaigns, followUps, issues, critical, checks, lateLaunch, lateSupport, timer] = await Promise.all([
        tasks({ limit: 1 }),
        tasks({ status: 'done', limit: 1 }),
        tasks({ open: true, blocked: false, limit: 5 }),
        tasks({ blocked: true, limit: 5 }),
        callAll('GET /api/v1/projects/{p}/milestones', { path, signal }),
        call('GET /api/v1/projects/{p}/budget', { path, signal }),
        call('GET /api/v1/projects/{p}/assets', { path, query: { unresolved: true, limit: 1 }, signal }),
        call('GET /api/v1/projects/{p}/risks', { path, query: { unresolved: true, limit: 1 }, signal }),
        call('GET /api/v1/projects/{p}/risks', { path, query: { review_overdue: true, today: localDay(), limit: 1 }, signal }),
        call('GET /api/v1/projects/{p}/decisions', { path, query: { revisit_overdue: true, today: localDay(), limit: 1 }, signal }),
        call('GET /api/v1/projects/{p}/reviews', { path, query: { finished: true, limit: 1 }, signal }),
        call('GET /api/v1/projects/{p}/posts', { path, query: { state: 'overdue', today: localDay(), limit: 1 }, signal }),
        call('GET /api/v1/projects/{p}/posts', { path, query: { state: 'scheduled', today: localDay(), limit: 5 }, signal }),
        call('GET /api/v1/projects/{p}/campaigns', { path, query: { open: true, limit: 5 }, signal }),
        call('GET /api/v1/projects/{p}/creators', { path, query: { follow_up_due: true, today: localDay(), limit: 1 }, signal }),
        call('GET /api/v1/projects/{p}/issues', { path, query: { unresolved: true, limit: 1 }, signal }),
        call('GET /api/v1/projects/{p}/issues', { path, query: { unresolved: true, severity: 'critical', limit: 1 }, signal }),
        call('GET /api/v1/projects/{p}/release-checks', { path, query: { blocking: true, limit: 1 }, signal }),
        call('GET /api/v1/projects/{p}/release-checks', { path, query: { kind: 'launch', overdue: true, today: localDay(), limit: 1 }, signal }),
        call('GET /api/v1/projects/{p}/release-checks', { path, query: { kind: 'support', overdue: true, today: localDay(), limit: 1 }, signal }),
        call('GET /api/v1/projects/{p}/timer', { path, signal }),
      ])
      return {
        all: all.total,
        done: done.total,
        ready,
        stuck,
        milestones,
        budget,
        unresolved: assets.total,
        risks,
        late: late.total,
        revisit: revisit.total,
        review: reviews.items[0],
        unposted: unposted.total,
        posts,
        campaigns,
        followUps: followUps.total,
        issues: issues.total,
        critical: critical.total,
        checks: checks.total,
        lateLaunch: lateLaunch.total,
        lateSupport: lateSupport.total,
        running: timer.running,
      }
    },
    [p.id],
  )
  const archive = async () => {
    const answer = await ask({
      title: `Archive “${p.name}”?`,
      text: 'It is hidden from the project list and cannot be edited until you unarchive it. Nothing is deleted, and it can still be exported.',
      ok: 'Archive',
      cancelFirst: true,
    })
    if (answer === null) return
    await call('POST /api/v1/projects/{p}/archive', { path: { p: p.id }, body: { revision: p.revision } })
    setPage('Overview')
    await reload()
    notify(`Archived “${p.name}”. Find it under Archived projects.`)
  }
  // Milestones arrive in plan order (target month, then as created); deferred and failed gates are not "next".
  const next = d?.milestones.find(g => g.status === 'pending' || g.status === 'ready_for_review')
  const attention = d?.milestones.filter(g => g.status === 'deferred' || g.status === 'failed') ?? []
  const warning = d ? gateWarning(p, d.milestones, { assets: d.unresolved, issues: d.critical, checks: d.checks }) : ''
  return (
    <>
      <button type="button" onClick={() => setEditing(true)}>
        Edit project
      </button>
      <ExportButton id={p.id} label="Export project" />
      <button type="button" onClick={() => run(archive)}>
        Archive project
      </button>
      {editing && <ProjectForm project={p} close={() => setEditing(false)} />}
      {d && (
        <>
          <div className="stats">
            {[
              ['Tasks', d.all],
              ['Completed', d.done],
              ['Blocked', d.stuck.total],
              p.actual_release_date
                ? ['Released', p.actual_release_date]
                : p.planned_release_date
                  ? ['Planned release', p.planned_release_date]
                  : ['Preferred release', p.preferred_release_month || 'Unset'],
              ...(isHidden('Budget', p)
                ? []
                : [['Budget remaining', d.budget.remaining ? money(d.budget.remaining.text, d.budget.currency) : 'Unset']]),
              ...(isHidden('Assets', p) ? [] : [['Assets without cleared rights', d.unresolved]]),
              ...(isHidden('Risks', p)
                ? []
                : [
                    ['Unresolved risks', d.risks.total],
                    // The list starts with the highest score.
                    ...(d.risks.items[0]?.score ? [['Highest risk score', d.risks.items[0].score]] : []),
                  ]),
              ...(isHidden('Issues', p)
                ? []
                : [
                    ['Unresolved issues', d.issues],
                    ['Critical issues', d.critical],
                  ]),
            ].map(([label, value]) => (
              <article key={label}>
                <small>{label}</small>
                <strong>{value}</strong>
              </article>
            ))}
          </div>
          <TimerNote project={p} running={d.running} />
          {planPassed(p) && <p className="warn">{planPassedText(p)} Both are on the Release page and the Roadmap.</p>}
          {warning && <p className="warn">{warning}</p>}
          {d.late > 0 && !isHidden('Risks', p) && <p className="warn">{overdueText(d.late)}</p>}
          {d.revisit > 0 && !isHidden('Decisions', p) && <p className="warn">{revisitText(d.revisit)}</p>}
          {d.unposted > 0 && !isHidden('Marketing', p) && <p className="warn">{latePosts(d.unposted)}</p>}
          {d.followUps > 0 && !isHidden('Creators', p) && <p className="warn">{followUpText(d.followUps)}</p>}
          {d.lateLaunch > 0 && !isHidden('Release', p) && <p className="warn">{overdueChecks('launch', d.lateLaunch)}</p>}
          {d.lateSupport > 0 && !isHidden('Release', p) && <p className="warn">{overdueChecks('support', d.lateSupport)}</p>}
          <h2>Next milestone</h2>
          {next ? (
            <article>
              <GateSummary project={p} g={next} />
              <ReviewButton key={next.id} project={p} g={next} />
            </article>
          ) : (
            <p>No open milestone</p>
          )}
          {attention.length > 0 && (
            <p className="warn">Deferred or failed: {attention.map(g => `${g.title} (${g.status})`).join(', ')}</p>
          )}
          <h2>Ready priorities</h2>
          <p className="muted">
            {d.ready.total
              ? `Top ${d.ready.items.length} of ${d.ready.total} ready tasks: pinned, then overdue, priority and due date.`
              : 'No ready tasks.'}
          </p>
          <TaskCards tasks={d.ready.items} project={p} />
          {/* Blocked tasks are listed apart from the ready ones (spec). */}
          {d.stuck.total > 0 && (
            <>
              <h2>Blocked</h2>
              <p className="muted">
                {d.stuck.items.length} of {d.stuck.total} blocked tasks.
              </p>
              <TaskCards tasks={d.stuck.items} project={p} />
            </>
          )}
          {!isHidden('Marketing', p) && <ComingUp campaigns={d.campaigns} posts={d.posts} />}
          {!isHidden('Reviews', p) && <LatestReview project={p} latest={d.review} />}
        </>
      )}
    </>
  )
}

export function Archived() {
  const { notify, reload, run, setPage } = useApp()
  const list = useLoad(async signal => {
    const all = await callAll('GET /api/v1/projects', { query: { include_archived: true }, signal })
    return all.filter(p => p.archived_at)
  }, [])
  const unarchive = async (p: ProjectOut) => {
    await call('POST /api/v1/projects/{p}/unarchive', { path: { p: p.id }, body: { revision: p.revision } })
    setPage('Overview')
    await reload(p.id)
    notify(`Unarchived “${p.name}”.`)
  }
  if (!list) return null
  if (!list.length) return <p>No archived projects.</p>
  return (
    <>
      <h2 className="unseen">Projects</h2>
      {list.map(p => (
        <article key={p.id}>
          <h3>{p.name}</h3>
          <p className="muted">Archived {p.archived_at} UTC</p>
          <ExportButton id={p.id} label="Export" of={p.name} />
          <button type="button" aria-label={`Unarchive: ${p.name}`} onClick={() => run(() => unarchive(p))}>
            Unarchive
          </button>
        </article>
      ))}
    </>
  )
}
