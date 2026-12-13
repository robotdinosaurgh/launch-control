import { useState } from 'react'
import { ApiError, call, callAll } from './api'
import type { CampaignOut, ContentIn, ContentOut, Page_CampaignOut_, Page_PostOut_, PostOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { RIGHTS, Source } from './assets'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { localZone, saveTimed, zones } from './event-form'
import { Table } from './money'
import { usePages } from './paging'
import { localDay } from './tasks'
import { useSettled } from './tasks-page'

// The app only keeps a record of posts. It never posts, and never opens or reads an address.

const CAMPAIGN: Record<CampaignOut['status'], string> = {
  planned: 'Planned',
  active: 'Active',
  finished: 'Finished',
  canceled: 'Canceled',
}
const CONTENT: Record<ContentOut['status'], string> = {
  idea: 'Idea',
  in_progress: 'In progress',
  ready: 'Ready',
  canceled: 'Canceled',
}
export const STATE: Record<PostOut['state'], string> = {
  unscheduled: 'Not planned yet',
  scheduled: 'Planned',
  overdue: 'Planned time passed',
  published: 'Published',
  canceled: 'Canceled',
}
const PLATFORMS = ['Bluesky', 'Discord', 'Instagram', 'Mailing list', 'Reddit', 'Steam', 'TikTok', 'X', 'YouTube']
const COUNTS = ['views', 'likes', 'comments', 'shares', 'clicks'] as const
const options = (labels: Record<string, string>): Option[] => Object.entries(labels)
const count = (n: number) => n.toLocaleString('en')
const days = (c: CampaignOut) => (c.start_date || c.end_date) && `${c.start_date ?? 'open'} to ${c.end_date ?? 'open'}`
/** The planned day, or the planned time on the clock of its own time zone. */
const planned = (x: PostOut) => x.scheduled_local?.replace('T', ' ') ?? x.scheduled_date ?? x.scheduled_utc

export const overdueText = (n: number) =>
  (n === 1 ? 'One post has a planned day or time that has passed.' : `${n} posts have a planned day or time that has passed.`) +
  ' Launch Control never posts for you: enter the day you published it, or plan it again.'

export function CampaignForm({ project, campaign: x, close }: ProjectPage & { campaign?: CampaignOut; close: () => void }) {
  const { ask, notify } = useApp()
  const p = project.id
  const fields: Field[] = [
    { name: 'title', label: 'Campaign', value: x?.title },
    { name: 'objective', label: 'Objective (what it should achieve)', value: x?.objective, type: 'textarea' },
    { name: 'start_date', label: 'First day', value: x?.start_date, type: 'date' },
    { name: 'end_date', label: 'Last day', value: x?.end_date, type: 'date' },
    { name: 'status', label: 'Status', value: x?.status ?? 'planned', type: 'select', options: options(CAMPAIGN) },
  ]
  const save = async (v: Entered) => {
    const body = {
      title: v.text('title') ?? '',
      objective: v.text('objective'),
      start_date: v.text('start_date'),
      end_date: v.text('end_date'),
      status: v.text('status') as CampaignOut['status'],
    }
    if (x) {
      const path = { p, i: x.id }
      await call('PATCH /api/v1/projects/{p}/campaigns/{i}', { path, body: { ...body, revision: x.revision } })
    } else {
      await call('POST /api/v1/projects/{p}/campaigns', { path: { p }, body })
    }
  }
  const archive = async () => {
    if (!x) return
    const answer = await ask({
      title: `Archive “${x.title}”?`,
      text: 'Do this for an entry made by mistake. For a campaign that is over, choose the status Finished or Canceled instead: it then stays in the list. An archived campaign cannot be brought back in the app yet. It stays in backups and exports.',
      ok: 'Archive campaign',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/campaigns/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    notify(`Archived “${x.title}”.`)
  }
  return (
    <FormDialog
      title={x ? 'Edit campaign' : 'New campaign'}
      fields={fields}
      save={save}
      close={close}
      other={x && { label: 'Archive campaign', action: archive }}
    />
  )
}

interface ContentFormProps extends ProjectPage {
  content?: ContentOut
  campaigns: CampaignOut[]
  /** The campaign of new content. */
  campaign?: string
  close: () => void
}

function ContentForm({ project, content: x, campaigns, campaign, close }: ContentFormProps) {
  const { ask, notify } = useApp()
  const p = project.id
  // The list may arrive after the form opens; until then the form offers the links the content already has.
  const assets = useLoad(signal => callAll('GET /api/v1/projects/{p}/assets', { path: { p }, signal }), [p])
  const fields: Field[] = [
    { name: 'title', label: 'Content', value: x?.title },
    { name: 'concept', label: 'Concept (what it shows or says)', value: x?.concept, type: 'textarea' },
    { name: 'status', label: 'Status', value: x?.status ?? 'idea', type: 'select', options: options(CONTENT) },
    {
      name: 'campaign_id',
      label: 'Campaign',
      value: x ? x.campaign?.id : campaign,
      type: 'select',
      options: [['', 'None'], ...campaigns.map((c): Option => [c.id, c.title])],
    },
    {
      name: 'asset_ids',
      label: 'Assets it uses',
      value: x?.assets.map(a => a.id) ?? [],
      type: 'multi',
      options: (assets ?? x?.assets ?? []).map((a): Option => [a.id, `${a.name} (rights: ${RIGHTS[a.rights_status]})`]),
    },
  ]
  const save = async (v: Entered) => {
    const body = {
      title: v.text('title') ?? '',
      concept: v.text('concept'),
      status: v.text('status') as NonNullable<ContentIn['status']>,
      campaign_id: v.text('campaign_id'),
      asset_ids: v.list('asset_ids'),
    }
    if (x) {
      const path = { p, i: x.id }
      await call('PATCH /api/v1/projects/{p}/content/{i}', { path, body: { ...body, revision: x.revision } })
    } else {
      await call('POST /api/v1/projects/{p}/content', { path: { p }, body })
    }
  }
  const archive = async () => {
    if (!x) return
    const n = x.posts.length
    const posts = n ? ` ${n === 1 ? 'Its post leaves' : `Its ${n} posts leave`} the list with it; nothing is removed from any platform.` : ''
    const answer = await ask({
      title: `Archive “${x.title}”?`,
      text: `Do this for an entry made by mistake. For an idea you dropped, choose the status Canceled instead: it then stays in the list.${posts} Archived content cannot be brought back in the app yet. It stays in backups and exports.`,
      ok: 'Archive content',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/content/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    notify(`Archived “${x.title}”.`)
  }
  return (
    <FormDialog
      title={x ? 'Edit content' : 'New content'}
      fields={fields}
      save={save}
      close={close}
      other={x && { label: 'Archive content', action: archive }}
    />
  )
}

interface PostFormProps extends ProjectPage {
  content: Pick<ContentOut, 'id' | 'title'>
  post?: PostOut
  close: () => void
}

export function PostForm({ project, content, post: x, close }: PostFormProps) {
  const { ask, notify } = useApp()
  const p = project.id
  const today = localDay()
  const [day, time] = (x?.scheduled_local ?? '').split('T')
  const zone = x?.timezone ?? localZone()
  const fields: Field[] = [
    { name: 'platform', label: 'Platform', value: x?.platform, options: PLATFORMS.map((n): Option => [n, n]) },
    { name: 'scheduled_date', label: 'Planned day', value: x?.scheduled_date ?? day, type: 'date' },
    { name: 'scheduled_local', label: 'Planned time (blank for any time that day)', value: time, type: 'time' },
    { name: 'timezone', label: 'Time zone (used only with a planned time)', value: zone, type: 'select', options: zones(zone) },
    { name: 'published_date', label: 'Published on (after you posted it yourself)', value: x?.published_date, type: 'date' },
    { name: 'url', label: 'Address of the post', value: x?.url },
    { name: 'results_date', label: 'Results read on', value: x?.results_date, type: 'date' },
    ...COUNTS.map((k): Field => ({ name: k, label: `${k[0]?.toUpperCase()}${k.slice(1)} (blank if not known)`, value: x?.[k], type: 'number' })),
    { name: 'results_note', label: 'Notes on the results', value: x?.results_note, type: 'textarea' },
  ]
  const when = (v: Entered) => {
    const [date, at, timezone] = ['scheduled_date', 'scheduled_local', 'timezone'].map(v.text)
    if (!at) return { scheduled_date: date ?? null, scheduled_local: null, timezone: null, scheduled_fold: null }
    if (!date) {
      const message = 'Enter the planned day too, or clear the planned time'
      throw new ApiError(message, 422, message, ['scheduled_date'])
    }
    const local = `${date}T${at.slice(0, 5)}`
    // Which of two equal clock times was meant is known only for a time that did not change.
    const same = local === x?.scheduled_local && timezone === x.timezone
    return {
      scheduled_date: null,
      scheduled_local: local,
      timezone: timezone ?? null,
      scheduled_fold: same ? (x.scheduled_fold as 0 | 1 | null) : null,
    }
  }
  const save = async (v: Entered) => {
    const rest = {
      platform: v.text('platform') ?? '',
      published_date: v.text('published_date'),
      url: v.text('url'),
      results_date: v.text('results_date'),
      views: v.number('views'),
      likes: v.number('likes'),
      comments: v.number('comments'),
      shares: v.number('shares'),
      clicks: v.number('clicks'),
      results_note: v.text('results_note'),
    }
    await saveTimed(ask, when(v), { scheduled_fold: 'Which planned time?' }, w =>
      x
        ? call('PATCH /api/v1/projects/{p}/posts/{i}', {
            path: { p, i: x.id },
            query: { today },
            body: { ...rest, ...w, revision: x.revision },
          })
        : call('POST /api/v1/projects/{p}/posts', {
            path: { p },
            query: { today },
            body: { ...rest, ...w, content_id: content.id },
          }),
    )
  }
  const archive = async () => {
    if (!x) return
    const answer = await ask({
      title: `Archive the ${x.platform} post?`,
      text: 'Do this for an entry made by mistake. Only this record leaves the list; nothing is removed from the platform. It cannot be brought back in the app yet. It stays in backups and exports.',
      ok: 'Archive post',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/posts/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    notify(`Archived the ${x.platform} post of “${content.title}”.`)
  }
  return (
    <FormDialog
      title={`${x ? 'Edit post' : 'New post'}: ${content.title}`}
      fields={fields}
      save={save}
      close={close}
      other={x && { label: 'Archive post', action: archive }}
    />
  )
}

function PostRow({ post: x, title, edit }: { post: PostOut; title: string; edit: () => void }) {
  const results = COUNTS.flatMap(k => (x[k] === null ? [] : `${count(x[k])} ${k}`))
  return (
    <tr>
      <td className="buttons">
        <button type="button" aria-label={`Edit post: ${title}, ${x.platform}`} onClick={edit}>
          Edit
        </button>
      </td>
      <th scope="row" className="text">
        {x.platform}
        {x.url && (
          <small>
            <Source url={x.url} />
          </small>
        )}
      </th>
      <td className={x.state === 'overdue' ? 'warn' : undefined}>{STATE[x.state]}</td>
      <td className="amount">
        {planned(x)}
        {x.timezone && <small>{x.timezone.replaceAll('_', ' ')}</small>}
      </td>
      <td className="amount">{x.published_date}</td>
      <td className="text">
        {results.join(', ')}
        {x.results_note && <small>{x.results_note}</small>}
        {x.results_date && <small>Read on {x.results_date}</small>}
      </td>
    </tr>
  )
}

/** The part of the Overview about marketing: what comes next. Nothing is shown while nothing is planned. */
export function ComingUp({ campaigns, posts }: { campaigns: Page_CampaignOut_; posts: Page_PostOut_ }) {
  const { setPage } = useApp()
  if (!campaigns.total && !posts.total) return null
  const shown = (list: { items: unknown[]; total: number }) => `${list.items.length} of ${list.total}`
  return (
    <>
      <h2>Marketing</h2>
      {campaigns.total > 0 && (
        <>
          <p className="muted">{shown(campaigns)} planned or active campaigns.</p>
          <ul aria-label="Campaigns">
            {campaigns.items.map(c => (
              <li key={c.id}>{[c.title, CAMPAIGN[c.status], days(c), c.posts ? `${c.published} of ${c.posts} posts published` : 'no posts yet'].filter(Boolean).join(' · ')}</li>
            ))}
          </ul>
        </>
      )}
      {posts.total > 0 && (
        <>
          <p className="muted">Next {shown(posts)} planned posts.</p>
          <ul aria-label="Planned posts">
            {posts.items.map(x => (
              <li key={x.id}>
                {planned(x)}
                {x.timezone && ` ${x.timezone.replaceAll('_', ' ')}`} · {x.platform}: {x.content_title}
              </li>
            ))}
          </ul>
        </>
      )}
      <button type="button" onClick={() => setPage('Marketing')}>
        Open marketing
      </button>
    </>
  )
}

type Filter = '' | 'overdue' | ContentOut['status']
type Open =
  | { form: 'campaign'; campaign?: CampaignOut }
  | { form: 'content'; content?: ContentOut }
  | { form: 'post'; content: ContentOut; post?: PostOut }

export function Marketing({ project }: ProjectPage) {
  const [open, setOpen] = useState<Open | null>(null)
  const [search, setSearch] = useState('')
  const [chosen, setCampaign] = useState('')
  const [filter, setFilter] = useState<Filter>('')
  const q = useSettled(search)
  const path = { p: project.id }
  const today = localDay()
  const campaigns = useLoad(signal => callAll('GET /api/v1/projects/{p}/campaigns', { path, signal }), [project.id])
  // A campaign that was archived is no longer a choice, so it must not stay on as a hidden filter.
  const campaign = campaigns && !campaigns.some(c => c.id === chosen) ? '' : chosen
  const late = useLoad(
    signal => call('GET /api/v1/projects/{p}/posts', { path, query: { state: 'overdue', today, limit: 1 }, signal }),
    [project.id],
  )
  const list = usePages<ContentOut>(
    (cursor, signal) => {
      const only = filter === 'overdue' ? { overdue: true } : { status: filter || undefined }
      const query = { q: q || undefined, campaign_id: campaign || undefined, ...only, today, cursor }
      return call('GET /api/v1/projects/{p}/content', { path, query, signal })
    },
    [project.id, q, campaign, filter],
  )
  const filtered = !!(q || campaign || filter)
  const close = () => setOpen(null)
  return (
    <>
      <p className="muted">Plan and record what you publish. Launch Control never posts, sends or looks up anything itself.</p>
      {!!late?.total && <p className="warn">{overdueText(late.total)}</p>}
      <h2>Campaigns</h2>
      <div className="toolbar">
        <button type="button" onClick={() => setOpen({ form: 'campaign' })}>
          New campaign
        </button>
      </div>
      {campaigns?.length === 0 && <p>No campaigns yet. A campaign groups content with one objective, such as a demo launch.</p>}
      {!!campaigns?.length && (
        <Table label="Campaigns" head={['Change', 'Campaign', 'Status', 'Days', 'Content', 'Posts published']}>
          {campaigns.map(c => (
            <tr key={c.id}>
              <td className="buttons">
                <button type="button" aria-label={`Edit campaign: ${c.title}`} onClick={() => setOpen({ form: 'campaign', campaign: c })}>
                  Edit
                </button>
              </td>
              <th scope="row" className="text">
                {c.title}
                {c.objective && <small>{c.objective}</small>}
              </th>
              <td>{CAMPAIGN[c.status]}</td>
              <td className="amount">
                {days(c)}
              </td>
              <td className="amount">{c.content}</td>
              <td className="amount">
                {c.published} of {c.posts}
              </td>
            </tr>
          ))}
        </Table>
      )}
      <h2>Content</h2>
      <div className="toolbar">
        <button type="button" onClick={() => setOpen({ form: 'content' })}>
          New content
        </button>
        <input
          type="search"
          placeholder="Search content"
          aria-label="Search content"
          maxLength={200}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select aria-label="Filter by campaign" value={campaign} onChange={e => setCampaign(e.target.value)}>
          <option value="">All campaigns</option>
          {campaigns?.map(c => (
            <option key={c.id} value={c.id}>
              {c.title}
            </option>
          ))}
        </select>
        <select aria-label="Filter content" value={filter} onChange={e => setFilter(e.target.value as Filter)}>
          <option value="">All content</option>
          <option value="overdue">Planned time passed</option>
          {options(CONTENT).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <p role="status" className="muted">
        {list && `Showing ${list.items.length} of ${list.total}${filtered ? ' (filtered)' : ''}`}
      </p>
      {list?.total === 0 && !filtered && (
        <p>No content yet. Write down an idea, then add a post for each platform you want to publish it on.</p>
      )}
      {list?.items.map(x => (
        <article key={x.id} aria-label={x.title}>
          <h3>{x.title}</h3>
          <p className="muted">
            {CONTENT[x.status]}
            {x.campaign && ` · Campaign: ${x.campaign.title}`}
          </p>
          {x.concept && <pre>{x.concept}</pre>}
          {x.assets.length > 0 && (
            <p>
              Assets:{' '}
              {x.assets.map((a, n) => (
                <span key={a.id}>
                  {n > 0 && ', '}
                  {a.name} <span className={a.rights_status === 'cleared' ? 'muted' : 'warn'}>(rights: {RIGHTS[a.rights_status]})</span>
                </span>
              ))}
            </p>
          )}
          {x.posts.length > 0 && (
            <Table label={`Posts: ${x.title}`} head={['Change', 'Platform', 'State', 'Planned', 'Published', 'Results']}>
              {x.posts.map(post => (
                <PostRow key={post.id} post={post} title={x.title} edit={() => setOpen({ form: 'post', content: x, post })} />
              ))}
            </Table>
          )}
          <div className="buttons">
            <button type="button" aria-label={`Edit: ${x.title}`} onClick={() => setOpen({ form: 'content', content: x })}>
              Edit
            </button>
            <button type="button" aria-label={`New post: ${x.title}`} onClick={() => setOpen({ form: 'post', content: x })}>
              New post
            </button>
          </div>
        </article>
      ))}
      {list?.more && (
        <button type="button" onClick={list.more}>
          Show more ({list.items.length} of {list.total} shown)
        </button>
      )}
      {open?.form === 'campaign' && <CampaignForm project={project} {...(open.campaign && { campaign: open.campaign })} close={close} />}
      {open?.form === 'content' && (
        <ContentForm
          project={project}
          campaigns={campaigns ?? []}
          campaign={campaign}
          {...(open.content && { content: open.content })}
          close={close}
        />
      )}
      {open?.form === 'post' && (
        <PostForm project={project} content={open.content} {...(open.post && { post: open.post })} close={close} />
      )}
    </>
  )
}
