import { useEffect, useRef, useState } from 'react'
import { call, callAll, downloadFile } from './api'
import type { ResourceItemOut, ResourceOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { named, Source } from './assets'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { Files } from './files'
import { Markdown } from './markdown'
import { Table } from './money'
import { usePages } from './paging'
import { words } from './tasks'
import { useSettled } from './tasks-page'

const savedAt = (at: string) => new Date(at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'medium' })

interface FormProps extends ProjectPage {
  resource?: ResourceOut
  close: () => void
  /** Called with the id of a new resource, or with '' when this one was archived. */
  go: (id: string) => void
}

function ResourceForm({ project, resource: r, close, go }: FormProps) {
  const { ask, notify } = useApp()
  const p = project.id
  // The list may arrive after the form opens; until then the form offers the links the resource already has.
  const tasks = useLoad(
    signal => callAll('GET /api/v1/projects/{p}/tasks', { path: { p }, query: { sort: 'created' }, signal }),
    [p],
  )
  const fields: Field[] = [
    { name: 'title', label: 'Title', value: r?.title },
    { name: 'body_markdown', label: 'Text (Markdown)', value: r?.body_markdown, type: 'markdown' },
    { name: 'tags', label: 'Tags, separated by commas', value: r?.tags.join(', ') },
    { name: 'source_url', label: 'Source (web address)', value: r?.source_url },
    { name: 'source_date', label: 'Source date', value: r?.source_date, type: 'date' },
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
      body_markdown: v.text('body_markdown'),
      tags: (v.text('tags') ?? '').split(',').map(t => t.trim()).filter(Boolean),
      source_url: v.text('source_url'),
      source_date: v.text('source_date'),
      task_ids: v.list('task_ids'),
    }
    if (r) {
      const path = { p, i: r.id }
      await call('PATCH /api/v1/projects/{p}/resources/{i}', { path, body: { ...body, revision: r.revision } })
    } else {
      go((await call('POST /api/v1/projects/{p}/resources', { path: { p }, body })).id)
    }
  }
  const archive = async () => {
    if (!r) return
    const answer = await ask({
      title: `Archive “${r.title}”?`,
      text: 'It leaves the list and cannot be brought back in the app yet. It stays in backups and exports, with all its versions and files.',
      ok: 'Archive resource',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/resources/{i}', { path: { p, i: r.id }, query: { revision: r.revision } })
    notify(`Archived “${r.title}”.`)
    go('')
  }
  return (
    <FormDialog
      title={r ? 'Edit resource' : 'New resource'}
      fields={fields}
      save={save}
      close={close}
      other={r && { label: 'Archive resource', action: archive }}
    />
  )
}

function ResourceFiles({ project, resource: r, close }: ProjectPage & { resource: ResourceOut; close: () => void }) {
  const p = project.id
  return (
    <Files
      id="resourcefiles"
      title="Files"
      about={r.title}
      noun="file"
      empty="No files yet."
      list={r.files}
      addLabel="Add a file: PDF, PNG, JPEG, WebP, HEIC or plain text"
      accept=".pdf,.png,.jpg,.jpeg,.webp,.heic,.heif,.txt,.md"
      removeText="It is taken off this resource. The file itself stays in the data folder and in backups."
      add={body => call('POST /api/v1/projects/{p}/resources/{i}/files', { path: { p, i: r.id }, body })}
      remove={async f => {
        const query = { revision: f.revision }
        await call('DELETE /api/v1/projects/{p}/resource-files/{i}', { path: { p, i: f.id }, query })
      }}
      download={f => downloadFile('resource-files', p, f)}
      close={close}
    />
  )
}

/** One resource to read, as it is now or as it was saved before. */
function Reader({ project, id, go }: ProjectPage & { id: string; go: (id: string) => void }) {
  const { ask, notify, reload, run } = useApp()
  const [open, setOpen] = useState<'edit' | 'files' | null>(null)
  const [chosen, setChosen] = useState('')
  const path = { p: project.id, i: id }
  const loaded = useLoad(
    async signal => {
      const [resource, versions] = await Promise.all([
        call('GET /api/v1/projects/{p}/resources/{i}', { path, signal }),
        callAll('GET /api/v1/projects/{p}/resources/{i}/versions', { path, signal }),
      ])
      return { resource, versions }
    },
    [project.id, id],
  )
  const old = useLoad(
    async signal =>
      chosen ? call('GET /api/v1/projects/{p}/resources/{i}/versions/{v}', { path: { ...path, v: chosen }, signal }) : null,
    [project.id, id, chosen],
  )
  const heading = useRef<HTMLHeadingElement>(null)
  const there = !!loaded
  useEffect(() => heading.current?.focus(), [there])
  const back = (
    <button type="button" onClick={() => go('')}>
      Back to the list
    </button>
  )
  if (!loaded) return <div className="toolbar">{back}</div>
  const { resource: r, versions } = loaded
  const shown = chosen && old?.id === chosen ? old : null // the answer for another version is not shown
  const restore = async () => {
    if (!shown) return
    const answer = await ask({
      title: 'Use this earlier text?',
      text: `The text saved ${savedAt(shown.saved_at)} becomes the current one. The text it replaces stays in the versions.`,
      ok: 'Use this text',
      cancelFirst: true,
    })
    if (answer === null) return
    const body = { body_markdown: shown.body_markdown, revision: r.revision }
    await call('PATCH /api/v1/projects/{p}/resources/{i}', { path, body })
    setChosen('')
    await reload()
    notify('The earlier text is the current one again.')
  }
  const text = chosen ? shown?.body_markdown : (r.body_markdown ?? '')
  const about = [r.filename && `Imported from ${r.filename}`, r.source_date && `Source date ${r.source_date}`]
  return (
    <>
      <div className="toolbar">
        {back}
        <button type="button" onClick={() => setOpen('edit')}>
          Edit
        </button>
        <button type="button" onClick={() => setOpen('files')}>
          Files ({r.files.length})
        </button>
        {versions.length > 1 && (
          <select aria-label="Version" value={chosen} onChange={e => setChosen(e.target.value)}>
            <option value="">Current text</option>
            {versions.slice(1).map(v => (
              <option key={v.id} value={v.id}>
                Saved {savedAt(v.saved_at)} ({v.characters} characters)
              </option>
            ))}
          </select>
        )}
      </div>
      <h2 ref={heading} tabIndex={-1}>
        {r.title}
      </h2>
      <p className="muted">
        {about.filter(Boolean).join(' · ')}
        {r.source_url && (
          <>
            {about.some(Boolean) && ' · '}
            Source: <Source url={r.source_url} />
          </>
        )}
      </p>
      {r.tags.length > 0 && <p>Tags: {r.tags.join(', ')}</p>}
      {r.tasks.length > 0 && <p>Linked tasks: {r.tasks.map(t => `${named(t)} (${words(t.status)})`).join(', ')}</p>}
      {shown && (
        <p className="warn">
          This is an earlier text, saved {savedAt(shown.saved_at)}.{' '}
          <button type="button" onClick={() => run(restore)}>
            Use this text
          </button>
        </p>
      )}
      {text === undefined ? <p>Loading…</p> : text.trim() ? <Markdown text={text} /> : <p className="muted">No text.</p>}
      {open === 'edit' && <ResourceForm project={project} resource={r} close={() => setOpen(null)} go={go} />}
      {open === 'files' && <ResourceFiles project={project} resource={r} close={() => setOpen(null)} />}
    </>
  )
}

export function Resources({ project }: ProjectPage) {
  const [reading, setReading] = useState('')
  const [adding, setAdding] = useState(false)
  const [search, setSearch] = useState('')
  const [tag, setTag] = useState('')
  const left = useRef('') // the resource just read: its button gets the focus back
  const q = useSettled(search)
  const path = { p: project.id }
  const tags = useLoad(signal => call('GET /api/v1/projects/{p}/resource-tags', { path, signal }), [project.id])
  const list = usePages<ResourceItemOut>(
    (cursor, signal) => {
      const query = { q: q || undefined, tag: tag || undefined, cursor }
      return call('GET /api/v1/projects/{p}/resources', { path, query, signal })
    },
    [project.id, q, tag],
  )
  const go = (id: string) => {
    left.current = id ? '' : reading
    setReading(id)
  }
  if (reading) return <Reader key={reading} project={project} id={reading} go={go} />
  // A tag that is no longer used stays in the list while it is the filter, so the filter is never hidden.
  const known = tags?.items ?? []
  const options = !tag || known.some(t => t.tag === tag) ? known : [...known, { tag, count: 0 }]
  return (
    <>
      <div className="toolbar">
        <button type="button" onClick={() => setAdding(true)}>
          New resource
        </button>
        <input
          type="search"
          placeholder="Search resources"
          aria-label="Search resources"
          maxLength={200}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select aria-label="Filter by tag" value={tag} onChange={e => setTag(e.target.value)}>
          <option value="">All tags</option>
          {options.map(t => (
            <option key={t.tag} value={t.tag}>
              {t.tag} ({t.count})
            </option>
          ))}
        </select>
      </div>
      <p role="status" className="muted">
        {list && `Showing ${list.items.length} of ${list.total}${q || tag ? ' (filtered)' : ''}`}
      </p>
      {list?.total === 0 && !q && !tag && (
        <p>No resources yet. Keep guides, notes and references here, written in Markdown.</p>
      )}
      {list && list.items.length > 0 && (
        <Table label="Resources" head={['Read', 'Resource', 'Tags', 'Source', 'Files', 'Linked tasks']}>
          {list.items.map(r => (
            <tr key={r.id}>
              <td className="buttons">
                <button
                  type="button"
                  aria-label={`Read: ${r.title}`}
                  ref={el => {
                    if (!el || left.current !== r.id) return
                    left.current = ''
                    el.focus()
                  }}
                  onClick={() => go(r.id)}
                >
                  Read
                </button>
              </td>
              <th scope="row" className="text">
                {r.title}
                {r.excerpt && <small>{r.excerpt}</small>}
              </th>
              <td className="text">{r.tags.join(', ')}</td>
              <td className="amount">
                {r.source_url && <Source url={r.source_url} />}
                {r.source_date && <small>{r.source_date}</small>}
              </td>
              <td>{r.files.length || ''}</td>
              <td className="text">{r.tasks.map(t => `${named(t)} (${words(t.status)})`).join('\n')}</td>
            </tr>
          ))}
        </Table>
      )}
      {list?.more && (
        <button type="button" onClick={list.more}>
          Show more ({list.items.length} of {list.total} shown)
        </button>
      )}
      {adding && <ResourceForm project={project} close={() => setAdding(false)} go={go} />}
    </>
  )
}
