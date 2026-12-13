import { useState } from 'react'
import { AskAi, Suggestions } from './ai-suggestion'
import { ApiError, call, callAll } from './api'
import type { AnalysisOut, FeedbackIn, FeedbackOut, FeedbackPatch, ThemeOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { named } from './assets'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { SEVERITIES, STATUSES as ISSUE_STATUSES } from './issues'
import { Table } from './money'
import { usePages } from './paging'
import { localDay, words } from './tasks'
import { useSettled } from './tasks-page'

// The original text is shown as it was written and never edited. What the user makes of it is in the review.

type Category = FeedbackOut['categories'][number]
type Sentiment = NonNullable<FeedbackOut['sentiment']>
type Status = FeedbackOut['status']
const CATEGORIES: Record<Category, string> = {
  bug: 'Bug',
  usability: 'Usability',
  onboarding: 'Onboarding',
  balance: 'Balance',
  content: 'Content',
  presentation: 'Presentation',
  accessibility: 'Accessibility',
  performance: 'Performance',
  localization: 'Localization',
  praise: 'Praise',
  unclear: 'Unclear',
}
const SENTIMENTS: Record<Sentiment, string> = { positive: 'Positive', mixed: 'Mixed', negative: 'Negative' }
const STATUSES: Record<Status, string> = {
  new: 'Not reviewed',
  proposed: 'Action proposed',
  approved: 'Action approved',
  no_action: 'No action',
  verified: 'Action done and verified',
}
const VISIBILITY: Record<FeedbackOut['visibility'], string> = {
  unknown: 'Not noted',
  public: 'In public: anyone can read it',
  private: 'In private: an email or a direct message',
}
const SOURCES = ['Steam review', 'Steam discussion', 'Discord', 'Email', 'Reddit', 'YouTube', 'itch.io']

const options = (labels: Record<string, string>): Option[] => Object.entries(labels)
const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`
/** Names a report in buttons and questions: where it is from, and how it starts. */
const nameOf = (x: FeedbackOut) => {
  const text = x.original_text.trim().replace(/\s+/g, ' ')
  return `${x.source}, ${x.text_removed ? 'text removed' : text.length > 50 ? text.slice(0, 50).trimEnd() + '…' : text}`
}

/** Categories, sentiment and severity, of the user's review or of a suggestion. */
const judged = (x: Pick<FeedbackOut, 'categories' | 'sentiment' | 'severity'>) =>
  [x.categories.map(k => CATEGORIES[k]).join(', '), x.sentiment && SENTIMENTS[x.sentiment], x.severity && `Severity: ${SEVERITIES[x.severity]}`]
    .filter(Boolean)
    .join(' · ')

/** Where a report came from. The text can be entered once and is not editable after that. */
function ReportForm({ project, report: x, sources, close }: ProjectPage & { report?: FeedbackOut; sources: string[]; close: () => void }) {
  const { ask, notify } = useApp()
  const p = project.id
  const today = localDay()
  const fields: Field[] = [
    ...(x
      ? []
      : [{ name: 'original_text', label: 'Original text, exactly as it was written (it cannot be changed later)', type: 'textarea' } as const]),
    {
      name: 'source',
      label: 'Source',
      value: x?.source,
      options: [...new Set([...sources, ...SOURCES])].map((s): Option => [s, s]),
    },
    { name: 'source_id', label: 'ID of the report at that source (finds duplicates)', value: x?.source_id },
    { name: 'url', label: 'Web address', value: x?.url },
    { name: 'received_date', label: 'Day it was written', value: x?.received_date, type: 'date' },
    { name: 'build', label: 'Build', value: x?.build },
    { name: 'language', label: 'Language', value: x?.language },
    { name: 'author_label', label: 'Author (a label such as Player 12 is enough)', value: x?.author_label },
    { name: 'visibility', label: 'Written', value: x?.visibility ?? 'unknown', type: 'select', options: options(VISIBILITY) },
  ]
  const save = async (v: Entered) => {
    const body = {
      source: v.text('source') ?? '',
      source_id: v.text('source_id'),
      url: v.text('url'),
      received_date: v.text('received_date'),
      build: v.text('build'),
      language: v.text('language'),
      author_label: v.text('author_label'),
      visibility: v.text('visibility') as NonNullable<FeedbackIn['visibility']>,
    }
    if (x) {
      const path = { p, i: x.id }
      await call('PATCH /api/v1/projects/{p}/feedback/{i}', { path, query: { today }, body: { ...body, revision: x.revision } })
      return
    }
    const add = (same_text_ok: boolean) =>
      call('POST /api/v1/projects/{p}/feedback', {
        path: { p },
        query: { today },
        body: { ...body, original_text: v.text('original_text') ?? '', same_text_ok },
      })
    try {
      await add(false)
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 409)) throw e
      const answer = await ask({
        title: 'Is this another report?',
        text: `${e.reason}.\n\nAdd it only if someone else wrote the same, or the same person wrote it again later. If it is the same report, cancel: it would be counted twice.`,
        ok: 'Add as another report',
        cancelFirst: true,
      })
      if (answer === null) throw new Cancelled()
      await add(true)
    }
  }
  const archive = async () => {
    if (!x) return
    const answer = await ask({
      title: `Archive this report (${nameOf(x)})?`,
      text: 'Do this for an entry made by mistake: it is no longer listed or counted. It cannot be brought back in the app yet, and it stays in backups and exports.\n\nIf somebody wants their text deleted, cancel and choose Remove text.',
      ok: 'Archive report',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/feedback/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    notify(`Archived a report (${nameOf(x)}).`)
  }
  return (
    <FormDialog
      title={x ? 'Edit details' : 'New feedback'}
      fields={fields}
      save={save}
      close={close}
      other={x && { label: 'Archive report', action: archive }}
    />
  )
}

/** What a suggestion adds to the review: only what the user has not judged yet. */
function suggested(x: FeedbackOut, a: AnalysisOut) {
  const blank = {
    ...(!x.categories.length && { categories: a.categories }),
    ...(!x.sentiment && a.sentiment && { sentiment: a.sentiment }),
    ...(!x.severity && a.severity && { severity: a.severity }),
    ...(!x.proposed_action && a.proposed_action && { proposed_action: a.proposed_action }),
  }
  return { ...blank, ...(x.status === 'new' && blank.proposed_action && { status: 'proposed' as const }) }
}
const FILLED: Record<string, string> = {
  categories: 'categories',
  sentiment: 'sentiment',
  severity: 'severity',
  proposed_action: 'proposed action',
  status: 'status',
}

/** The review of a report. With a suggestion of an AI, it starts filled in, and is the user's only once they save it. */
function ReviewForm({
  project,
  report,
  from,
  themes,
  close,
}: ProjectPage & { report: FeedbackOut; from?: AnalysisOut; themes: ThemeOut[] | null; close: () => void }) {
  const p = project.id
  const filled = from ? suggested(report, from) : {}
  const x: FeedbackOut = { ...report, ...filled }
  // The lists may arrive after the form opens; until then the form offers the links the report already has.
  const lists = useLoad(
    async signal => {
      const path = { p }
      const [tasks, issues] = await Promise.all([
        callAll('GET /api/v1/projects/{p}/tasks', { path, query: { sort: 'created' }, signal }),
        callAll('GET /api/v1/projects/{p}/issues', { path, signal }),
      ])
      return { tasks, issues }
    },
    [p],
  )
  const fields: Field[] = [
    {
      name: 'original_text',
      label: 'Original text (cannot be changed)',
      value: x.text_removed ? 'Removed for privacy' : x.original_text,
      type: 'textarea',
      readOnly: true,
    },
    { name: 'categories', label: 'Categories', value: x.categories, type: 'checks', options: options(CATEGORIES) },
    {
      name: 'sentiment',
      label: 'Sentiment (the tone)',
      value: x.sentiment,
      type: 'select',
      options: [['', 'Not judged'], ...options(SENTIMENTS)],
    },
    {
      name: 'severity',
      label: 'Severity of the problem (also in a friendly text)',
      value: x.severity,
      type: 'select',
      options: [
        ['', 'Not judged'],
        ['critical', 'Critical: must not be released (crash, lost save, no way to go on)'],
        ['major', 'Major: hurts the game for many players'],
        ['minor', 'Minor: annoying, with a way around it'],
        ['trivial', 'Trivial: hardly noticed'],
      ],
    },
    {
      name: 'theme_ids',
      label: 'Themes',
      value: x.themes.map(t => t.id),
      type: 'multi',
      options: (themes ?? x.themes).map((t): Option => [t.id, t.title]),
    },
    { name: 'proposed_action', label: 'Proposed action', value: x.proposed_action, type: 'textarea' },
    {
      name: 'status',
      label: 'Status',
      value: x.status,
      type: 'select',
      options: [
        ['new', 'Not reviewed yet'],
        ['proposed', 'Action proposed: not decided yet'],
        ['approved', 'Action approved: link a task, or make one from the list'],
        ['no_action', 'No action needed'],
        ['verified', 'Action done and verified: an update solved it'],
      ],
    },
    { name: 'review_note', label: 'Note (for a verified action: how you checked it, and in which build)', value: x.review_note, type: 'textarea' },
    {
      name: 'issue_ids',
      label: 'Linked issues',
      value: x.issues.map(i => i.id),
      type: 'multi',
      options: (lists?.issues ?? x.issues).map((i): Option => [i.id, `${i.title} (${SEVERITIES[i.severity]}, ${ISSUE_STATUSES[i.status]})`]),
    },
    {
      name: 'task_ids',
      label: 'Linked tasks',
      value: x.tasks.map(t => t.id),
      type: 'multi',
      options: (lists?.tasks ?? x.tasks).map((t): Option => [t.id, named(t)]),
    },
  ]
  const save = async (v: Entered) => {
    const body: FeedbackPatch = {
      categories: v.list('categories') as Category[],
      sentiment: v.text('sentiment') as Sentiment | null,
      severity: v.text('severity') as FeedbackOut['severity'],
      theme_ids: v.list('theme_ids'),
      proposed_action: v.text('proposed_action'),
      status: v.text('status') as Status,
      review_note: v.text('review_note'),
      issue_ids: v.list('issue_ids'),
      task_ids: v.list('task_ids'),
      ...(from && { analysis_id: from.id, analysis_revision: from.revision }),
      revision: x.revision,
    }
    await call('PATCH /api/v1/projects/{p}/feedback/{i}', { path: { p, i: x.id }, query: { today: localDay() }, body })
  }
  const names = Object.keys(filled).map(k => FILLED[k])
  const intro = from && (
    <p className="warn">
      {names.length ? `Filled in from the suggestion of an AI: ${names.join(', ')}.` : 'Nothing was filled in from the suggestion.'} What you
      had entered yourself is unchanged. Check everything against the original text: saving makes it your review.
    </p>
  )
  return <FormDialog title="Review feedback" intro={intro} fields={fields} save={save} close={close} />
}

function ThemeForm({ project, theme: x, close }: ProjectPage & { theme?: ThemeOut; close: () => void }) {
  const { ask, notify } = useApp()
  const p = project.id
  const fields: Field[] = [
    { name: 'title', label: 'Theme', value: x?.title },
    { name: 'description', label: 'What belongs to it', value: x?.description, type: 'textarea' },
  ]
  const save = async (v: Entered) => {
    const body = { title: v.text('title') ?? '', description: v.text('description') }
    if (x) await call('PATCH /api/v1/projects/{p}/themes/{i}', { path: { p, i: x.id }, body: { ...body, revision: x.revision } })
    else await call('POST /api/v1/projects/{p}/themes', { path: { p }, body })
  }
  const archive = async () => {
    if (!x) return
    const answer = await ask({
      title: `Archive “${x.title}”?`,
      text: `${many(x.reports, 'report')} will lose this theme and stay otherwise unchanged. It cannot be brought back in the app yet. It stays in backups and exports.`,
      ok: 'Archive theme',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/themes/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    notify(`Archived “${x.title}”.`)
  }
  return (
    <FormDialog
      title={x ? 'Edit theme' : 'New theme'}
      fields={fields}
      save={save}
      close={close}
      other={x && { label: 'Archive theme', action: archive }}
    />
  )
}

/** Every theme says how many reports it has, out of how many, from when and from where. */
function Themes({ themes, open }: { themes: ThemeOut[]; open: (theme?: ThemeOut) => void }) {
  return (
    <>
      <h2>Themes</h2>
      <p className="muted">
        A theme groups reports about the same thing. The counts cover only the reports recorded here, so they do not show how common something is
        among all players.
      </p>
      <div className="toolbar">
        <button type="button" onClick={() => open()}>
          New theme
        </button>
      </div>
      {themes.length === 0 && <p>No themes yet.</p>}
      {themes.length > 0 && (
        <Table label="Themes" head={['Change', 'Theme', 'Reports', 'Written', 'Sources', 'Sentiment']}>
          {themes.map(t => (
            <tr key={t.id}>
              <td className="buttons">
                <button type="button" aria-label={`Edit theme: ${t.title}`} onClick={() => open(t)}>
                  Edit
                </button>
              </td>
              <th scope="row" className="text">
                {t.title}
                {t.description && <small>{t.description}</small>}
              </th>
              <td className="amount">
                {t.reports} of {t.sample}
              </td>
              <td className="text">
                {t.first_day && (t.first_day === t.last_day ? t.first_day : `${t.first_day} to ${t.last_day}`)}
                {t.undated > 0 && <small>{many(t.undated, 'report')} without a day</small>}
              </td>
              <td className="text">{t.sources.map(s => `${s.source}: ${s.count}`).join('\n')}</td>
              <td className="text">
                {[...options(SENTIMENTS), ['unknown', 'Not judged'] as const]
                  .flatMap(([k, label]) => t.sentiments[k as keyof ThemeOut['sentiments']] ? `${label}: ${t.sentiments[k as keyof ThemeOut['sentiments']]}` : [])
                  .join('\n')}
              </td>
            </tr>
          ))}
        </Table>
      )}
    </>
  )
}

function Original({ report: x }: { report: FeedbackOut }) {
  if (x.text_removed) return <p className="muted">The text was removed for privacy.</p>
  if (x.original_text.length <= 600) return <pre>{x.original_text}</pre>
  return (
    <details>
      <summary>{x.original_text.slice(0, 300).trimEnd()}… (show the whole text)</summary>
      <pre>{x.original_text}</pre>
    </details>
  )
}

type Open =
  | { form: 'report'; report?: FeedbackOut }
  | { form: 'review'; report: FeedbackOut; from?: AnalysisOut }
  | { form: 'ai'; report: FeedbackOut }
  | { form: 'theme'; theme?: ThemeOut }
type Filter = '' | 'critical_unlinked' | Status

export function Feedback({ project }: ProjectPage) {
  const { ask, notify, reload, run } = useApp()
  const [open, setOpen] = useState<Open | null>(null)
  const [search, setSearch] = useState('')
  const [source, setSource] = useState('')
  const [category, setCategory] = useState<Category | ''>('')
  const [sentiment, setSentiment] = useState<Sentiment | ''>('')
  const [filter, setFilter] = useState<Filter>('')
  const [chosen, setTheme] = useState('')
  const q = useSettled(search)
  const path = { p: project.id }
  const summary = useLoad(signal => call('GET /api/v1/projects/{p}/feedback-summary', { path, signal }), [project.id])
  const themes = useLoad(signal => callAll('GET /api/v1/projects/{p}/themes', { path, signal }), [project.id])
  const theme = themes?.some(t => t.id === chosen) ? chosen : '' // an archived theme is no longer a filter
  const list = usePages<FeedbackOut>(
    (cursor, signal) => {
      const query = {
        q: q || undefined,
        source: source || undefined,
        category: category || undefined,
        sentiment: sentiment || undefined,
        theme: theme || undefined,
        ...(filter === 'critical_unlinked' ? { critical_unlinked: true } : { status: filter || undefined }),
        cursor,
      }
      return call('GET /api/v1/projects/{p}/feedback', { path, query, signal })
    },
    [project.id, q, source, category, sentiment, theme, filter],
  )
  const sources = summary?.sources.map(s => s.source) ?? []
  const filtered = !!(q || source || category || sentiment || theme || filter)
  const close = () => setOpen(null)

  const newTask = (x: FeedbackOut) =>
    run(async () => {
      const title = await ask({
        title: 'Make a task of this action?',
        text: `${x.proposed_action ?? ''}\n\nThe action becomes the description of the task, and the task is linked to this report.`,
        ok: 'Make task',
        input: {
          label: 'Task',
          value: (x.proposed_action ?? '').split('\n')[0]?.slice(0, 200),
          required: 'Enter a name for the task, or cancel.',
        },
      })
      if (title === null) return
      const body = { title, revision: x.revision }
      await call('POST /api/v1/projects/{p}/feedback/{i}/task', { path: { p: project.id, i: x.id }, body })
      await reload()
      notify(`Made the task “${title.trim()}”.`)
    })
  const removeText = (x: FeedbackOut) =>
    run(async () => {
      const answer = await ask({
        title: 'Remove this text for good?',
        text: `${nameOf(x)}\n\nThe text, author, address, ID and suggestions by an AI are deleted and cannot be brought back. The report stays counted, with your review and its links.\n\nBackups and exports made before still have the text; delete those files yourself if you need to. Your own notes, tasks and issues are not changed.`,
        ok: 'Remove text',
        cancelFirst: true,
      })
      if (answer === null) return
      const body = { revision: x.revision }
      await call('POST /api/v1/projects/{p}/feedback/{i}/remove-text', { path: { p: project.id, i: x.id }, body })
      await reload()
      notify('Removed the text of a report.')
    })

  return (
    <>
      <p className="muted">
        What players and others wrote, word for word, and what you make of it. Launch Control never replies, and never makes a
        task by itself.
      </p>
      <div className="toolbar">
        <button type="button" onClick={() => setOpen({ form: 'report' })}>
          New feedback
        </button>
        <input
          type="search"
          placeholder="Search feedback"
          aria-label="Search feedback"
          maxLength={200}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select aria-label="Filter by source" value={source} onChange={e => setSource(e.target.value)}>
          <option value="">All sources</option>
          {/* The chosen source stays in the list, even when its last report was changed or archived. */}
          {(source && !sources.includes(source) ? [source, ...sources] : sources).map(s => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <select aria-label="Filter by category" value={category} onChange={e => setCategory(e.target.value as Category | '')}>
          <option value="">All categories</option>
          {options(CATEGORIES).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
        <select aria-label="Filter by sentiment" value={sentiment} onChange={e => setSentiment(e.target.value as Sentiment | '')}>
          <option value="">All sentiments</option>
          {options(SENTIMENTS).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
        <select aria-label="Filter by status" value={filter} onChange={e => setFilter(e.target.value as Filter)}>
          <option value="">All statuses</option>
          <option value="critical_unlinked">Critical, no issue yet</option>
          {options(STATUSES).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
        {!!themes?.length && (
          <select aria-label="Filter by theme" value={theme} onChange={e => setTheme(e.target.value)}>
            <option value="">All themes</option>
            {themes.map(t => (
              <option key={t.id} value={t.id}>
                {t.title}
              </option>
            ))}
          </select>
        )}
      </div>
      {!!summary?.critical_unlinked && (
        <p className="warn">
          Critical feedback without an issue: {summary.critical_unlinked}. The release gate checks issues, not feedback: link each
          one to an issue.
        </p>
      )}
      <p role="status" className="muted">
        {list && `Showing ${list.items.length} of ${list.total}${filtered ? ' (filtered)' : ''}`}
        {!!summary?.unreviewed && ` · ${summary.unreviewed} not reviewed`}
      </p>
      {list?.total === 0 && !filtered && <p>No feedback yet. Copy in what somebody wrote, and where they wrote it.</p>}
      <h2 className="unseen">Reports</h2>
      {list?.items.map(x => (
        <article key={x.id} aria-label={nameOf(x)}>
          <h3>
            {x.source}
            {x.status === 'new' && <span className="badge">Not reviewed</span>}
            {x.severity === 'critical' && <span className="badge">Critical</span>}
          </h3>
          <p className="muted">
            {[x.received_date ?? 'No day', x.author_label, x.build && `Build ${x.build}`, x.language, x.source_id && `ID ${x.source_id}`, x.visibility === 'private' && 'Written in private']
              .filter(Boolean)
              .join(' · ')}
            {x.url && (
              <>
                {' · '}
                <a href={x.url} target="_blank" rel="noopener noreferrer">
                  Open the original
                </a>
              </>
            )}
          </p>
          <Original report={x} />
          {x.same_text > 0 && <p className="muted">Same text in {many(x.same_text, 'other report')}.</p>}
          <dl>
            {(x.categories.length > 0 || x.sentiment || x.severity) && (
              <>
                <dt>Categories, sentiment and severity</dt>
                <dd>{judged(x)}</dd>
              </>
            )}
            {x.themes.length > 0 && (
              <>
                <dt>Themes</dt>
                <dd>{x.themes.map(t => t.title).join(', ')}</dd>
              </>
            )}
            {(x.status !== 'new' || x.proposed_action) && (
              <>
                <dt>{STATUSES[x.status]}</dt>
                <dd>{x.proposed_action ?? '–'}</dd>
              </>
            )}
            {x.review_note && (
              <>
                <dt>Note</dt>
                <dd>{x.review_note}</dd>
              </>
            )}
            {x.issues.length > 0 && (
              <>
                <dt>Linked issues</dt>
                <dd>{x.issues.map(i => `${i.title} (${SEVERITIES[i.severity]}, ${ISSUE_STATUSES[i.status]})`).join('\n')}</dd>
              </>
            )}
            {x.tasks.length > 0 && (
              <>
                <dt>Linked tasks</dt>
                <dd>{x.tasks.map(t => `${named(t)} (${words(t.status)})`).join('\n')}</dd>
              </>
            )}
          </dl>
          <Suggestions project={project} report={x} name={nameOf(x)} judged={judged} use={from => setOpen({ form: 'review', report: x, from })} />
          {x.status === 'approved' && !x.tasks.length && !x.issues.length && <p className="warn">Approved, but no task or issue is linked yet.</p>}
          <div className="buttons">
            <button type="button" aria-label={`Review: ${nameOf(x)}`} onClick={() => setOpen({ form: 'review', report: x })}>
              Review
            </button>
            <button type="button" aria-label={`Details: ${nameOf(x)}`} onClick={() => setOpen({ form: 'report', report: x })}>
              Details
            </button>
            {x.status === 'approved' && (
              <button type="button" aria-label={`New task: ${nameOf(x)}`} onClick={() => newTask(x)}>
                New task
              </button>
            )}
            {!x.text_removed && (
              <button type="button" aria-label={`Ask an AI: ${nameOf(x)}`} onClick={() => setOpen({ form: 'ai', report: x })}>
                Ask an AI
              </button>
            )}
            {!x.text_removed && (
              <button type="button" aria-label={`Remove text: ${nameOf(x)}`} onClick={() => removeText(x)}>
                Remove text
              </button>
            )}
          </div>
        </article>
      ))}
      {list?.more && (
        <button type="button" onClick={list.more}>
          Show more ({list.items.length} of {list.total} shown)
        </button>
      )}
      {themes && <Themes themes={themes} open={t => setOpen({ form: 'theme', ...(t && { theme: t }) })} />}
      {open?.form === 'report' && <ReportForm project={project} sources={sources} {...(open.report && { report: open.report })} close={close} />}
      {open?.form === 'review' && <ReviewForm project={project} report={open.report} {...(open.from && { from: open.from })} themes={themes} close={close} />}
      {open?.form === 'ai' && <AskAi project={project} report={open.report} close={close} />}
      {open?.form === 'theme' && <ThemeForm project={project} {...(open.theme && { theme: open.theme })} close={close} />}
    </>
  )
}
