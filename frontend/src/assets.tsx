import { useState } from 'react'
import { call, callAll, downloadFile } from './api'
import type { AssetOut, AssetReviewIn } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { Files } from './files'
import { Table } from './money'
import { usePages } from './paging'
import { words } from './tasks'
import { useSettled } from './tasks-page'

type Rights = AssetOut['rights_status']
export const RIGHTS: Record<Rights, string> = {
  unknown: 'Unknown',
  needs_review: 'Needs review',
  cleared: 'Cleared',
  not_allowed: 'Not allowed',
}
const REOPENED = 'Its rights need a review again.'
const suggest = (...values: string[]) => values.map((v): Option => [v, v])
export const named = (t: { external_id: string | null; title: string }) => [t.external_id, t.title].filter(Boolean).join(' ')

interface FormProps extends ProjectPage {
  asset: AssetOut
  close: () => void
}

function AssetForm({ project, asset: a, close }: ProjectPage & { asset?: AssetOut; close: () => void }) {
  const { ask, notify } = useApp()
  const p = project.id
  // The list may arrive after the form opens; until then the form offers the links the asset already has.
  const tasks = useLoad(
    signal => callAll('GET /api/v1/projects/{p}/tasks', { path: { p }, query: { sort: 'created' }, signal }),
    [p],
  )
  const fields: Field[] = [
    { name: 'name', label: 'Name', value: a?.name },
    {
      name: 'kind',
      label: 'Type',
      value: a?.kind,
      options: suggest('Artwork', 'Animation', '3D model', 'Music', 'Sound', 'Voice', 'Font', 'Text', 'Code', 'Plugin'),
    },
    { name: 'path_hint', label: 'Where the file is (a note; the app never opens it)', value: a?.path_hint },
    {
      name: 'origin',
      label: 'Origin (who or what made it)',
      value: a?.origin,
      options: suggest('Made by us', 'Commissioned', 'Bought', 'Free download', 'AI generated'),
    },
    { name: 'model_version', label: 'Version (for AI output, the model and its version)', value: a?.model_version },
    { name: 'source_url', label: 'Source address (starts with https)', value: a?.source_url },
    {
      name: 'license',
      label: 'License or permission (entering it does not clear the rights; a review does)',
      value: a?.license,
      options: suggest('Own work', 'Written agreement', 'CC0 1.0', 'CC BY 4.0', 'MIT', 'SIL OFL 1.1'),
    },
    { name: 'attribution', label: 'Attribution (the credit text to show)', value: a?.attribution, type: 'textarea' },
    {
      name: 'task_ids',
      label: 'Linked tasks',
      value: a?.tasks.map(t => t.id) ?? [],
      type: 'multi',
      options: (tasks ?? a?.tasks ?? []).map((t): Option => [t.id, named(t)]),
    },
  ]
  const save = async (v: Entered) => {
    const body = {
      name: v.text('name') ?? '',
      kind: v.text('kind'),
      path_hint: v.text('path_hint'),
      origin: v.text('origin'),
      model_version: v.text('model_version'),
      source_url: v.text('source_url'),
      license: v.text('license'),
      attribution: v.text('attribution'),
      task_ids: v.list('task_ids'),
    }
    if (a) {
      const r = await call('PATCH /api/v1/projects/{p}/assets/{i}', {
        path: { p, i: a.id },
        body: { ...body, revision: a.revision },
      })
      if (r.reopened) notify(`“${body.name.trim()}” was cleared for what it was before this change. ${REOPENED}`)
    } else {
      await call('POST /api/v1/projects/{p}/assets', { path: { p }, body })
    }
  }
  const archive = async () => {
    if (!a) return
    const answer = await ask({
      title: `Archive “${a.name}”?`,
      text: 'Do this when the game no longer uses it. It leaves this list, also as an open question about rights, and cannot be brought back in the app yet. It stays in backups and exports.',
      ok: 'Archive asset',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/assets/{i}', { path: { p, i: a.id }, query: { revision: a.revision } })
    notify(`Archived “${a.name}”.`)
  }
  return (
    <FormDialog
      title={a ? 'Edit asset' : 'New asset'}
      fields={fields}
      save={save}
      close={close}
      other={a && { label: 'Archive asset', action: archive }}
    />
  )
}

function ReviewForm({ project, asset: a, close }: FormProps) {
  const fields: Field[] = [
    {
      name: 'decision',
      label: `May this game use it commercially? (license: ${a.license ?? 'not entered'}; evidence files: ${a.evidence.length})`,
      value: a.rights_status === 'unknown' ? 'needs_review' : a.rights_status,
      type: 'select',
      options: [
        ['needs_review', 'Needs review: not decided yet'],
        ['cleared', 'Cleared: I checked the license and it allows this'],
        ['not_allowed', 'Not allowed: replace it or get permission'],
      ],
    },
    { name: 'review_note', label: 'Review note (what the decision is based on)', type: 'textarea' },
  ]
  const save = async (v: Entered) => {
    await call('POST /api/v1/projects/{p}/assets/{i}/review', {
      path: { p: project.id, i: a.id },
      body: {
        decision: v.text('decision') as AssetReviewIn['decision'],
        review_note: v.text('review_note') ?? '',
        revision: a.revision,
      },
    })
  }
  return <FormDialog title={'Review rights: ' + a.name} fields={fields} save={save} close={close} ok="Record review" />
}

function Evidence({ project, asset, close }: FormProps) {
  const path = { p: project.id, i: asset.id }
  const loaded = useLoad(
    async signal => {
      const [a, reviews] = await Promise.all([
        call('GET /api/v1/projects/{p}/assets/{i}', { path, signal }),
        callAll('GET /api/v1/projects/{p}/assets/{i}/reviews', { path, signal }),
      ])
      return { a, reviews }
    },
    [project.id, asset.id],
  )
  const a = loaded?.a ?? asset
  return (
    <Files
      id="evidence"
      title="License evidence"
      about={`${a.name} · ${RIGHTS[a.rights_status]}`}
      noun="evidence"
      empty="No evidence files yet. Attach the license text, the invoice or the written permission."
      list={a.evidence}
      addLabel="Add evidence: PDF, PNG, JPEG, WebP, HEIC or plain text"
      accept=".pdf,.png,.jpg,.jpeg,.webp,.heic,.heif,.txt,.md"
      removeText={
        'It is taken off this asset. The file itself stays in the data folder and in backups.' +
        (a.rights_status === 'cleared' ? ' The rights are cleared with this file, so they will need a review again.' : '')
      }
      add={body => call('POST /api/v1/projects/{p}/assets/{i}/evidence', { path, body })}
      remove={async f => {
        const query = { revision: f.revision }
        const r = await call('DELETE /api/v1/projects/{p}/evidence/{i}', { path: { p: project.id, i: f.id }, query })
        if (r.reopened) return REOPENED
      }}
      download={f => downloadFile('evidence', project.id, f)}
      close={close}
    >
      <h3>Review history</h3>
      {loaded?.reviews.length === 0 && <p>No reviews recorded yet.</p>}
      <ol>
        {loaded?.reviews.map((r, n) => (
          <li key={loaded.reviews.length - n}>
            <strong>
              {r.at.slice(0, 10)}: {RIGHTS[r.previous_status]} → {RIGHTS[r.status]}
            </strong>
            {r.changed && <p>Taken back because this changed: {r.changed.map(words).join(', ')}</p>}
            {r.review_note && <p>Note: {r.review_note}</p>}
            {!r.changed && (
              <p>
                License: {r.license ?? 'not entered'}. Evidence files: {r.evidence.join(', ') || 'none'}.
              </p>
            )}
          </li>
        ))}
      </ol>
    </Files>
  )
}

/** Only web addresses become links, whatever the database holds. The app itself never opens them. */
export function Source({ url }: { url: string }) {
  if (!URL.canParse(url) || !['http:', 'https:'].includes(new URL(url).protocol)) return url
  return (
    <a href={url} target="_blank" rel="noopener noreferrer">
      {new URL(url).hostname}
    </a>
  )
}

type Filter = '' | 'unresolved' | Rights
type Open = { what: 'edit'; asset?: AssetOut } | { what: 'review' | 'evidence'; asset: AssetOut }

export function Assets({ project }: ProjectPage) {
  const [open, setOpen] = useState<Open | null>(null)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<Filter>('')
  const q = useSettled(search)
  const path = { p: project.id }
  const unresolved = useLoad(
    signal => call('GET /api/v1/projects/{p}/assets', { path, query: { unresolved: true, limit: 1 }, signal }),
    [project.id],
  )
  const list = usePages<AssetOut>(
    (cursor, signal) => {
      const rights = filter === 'unresolved' ? { unresolved: true } : { rights: filter || undefined }
      return call('GET /api/v1/projects/{p}/assets', { path, query: { q: q || undefined, ...rights, cursor }, signal })
    },
    [project.id, q, filter],
  )
  const close = () => setOpen(null)
  return (
    <>
      <div className="toolbar">
        <button type="button" onClick={() => setOpen({ what: 'edit' })}>
          New asset
        </button>
        <input
          type="search"
          placeholder="Search assets"
          aria-label="Search assets"
          maxLength={200}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select aria-label="Filter by rights" value={filter} onChange={e => setFilter(e.target.value as Filter)}>
          <option value="">All rights</option>
          <option value="unresolved">Without cleared rights</option>
          {Object.entries(RIGHTS).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
      </div>
      {!!unresolved?.total && (
        <p className="warn">Assets without cleared rights: {unresolved.total}. Review each one before you release.</p>
      )}
      <p role="status" className="muted">
        {list && `Showing ${list.items.length} of ${list.total}${q || filter ? ' (filtered)' : ''}`}
      </p>
      {list?.total === 0 && !q && !filter && (
        <p>No assets yet. List the art, sound, fonts and code the game uses, and where each one comes from.</p>
      )}
      {list && list.items.length > 0 && (
        <Table label="Assets" head={['Change', 'Asset', 'Rights', 'License', 'Origin', 'Source', 'Linked tasks']}>
          {list.items.map(a => (
            <tr key={a.id}>
              <td className="buttons">
                <button type="button" aria-label={`Edit: ${a.name}`} onClick={() => setOpen({ what: 'edit', asset: a })}>
                  Edit
                </button>
                <button type="button" aria-label={`Review: ${a.name}`} onClick={() => setOpen({ what: 'review', asset: a })}>
                  Review
                </button>
                <button
                  type="button"
                  aria-label={`Evidence (${a.evidence.length}): ${a.name}`}
                  onClick={() => setOpen({ what: 'evidence', asset: a })}
                >
                  Evidence ({a.evidence.length})
                </button>
              </td>
              <th scope="row" className="text">
                {a.name}
                {a.kind && <small>{a.kind}</small>}
              </th>
              <td className="amount">
                <span className={a.rights_status === 'cleared' ? '' : 'warn'}>{RIGHTS[a.rights_status]}</span>
                {a.rights_status === 'cleared' && !a.evidence.length && <small>No evidence file</small>}
              </td>
              <td className="text">{a.license ?? <span className="warn">Missing</span>}</td>
              <td className="text">
                {a.origin}
                {a.model_version && <small>{a.model_version}</small>}
              </td>
              <td>{a.source_url && <Source url={a.source_url} />}</td>
              <td className="text">{a.tasks.map(t => `${named(t)} (${words(t.status)})`).join('\n')}</td>
            </tr>
          ))}
        </Table>
      )}
      {list?.more && (
        <button type="button" onClick={list.more}>
          Show more ({list.items.length} of {list.total} shown)
        </button>
      )}
      {open?.what === 'edit' && <AssetForm project={project} {...(open.asset && { asset: open.asset })} close={close} />}
      {open?.what === 'review' && <ReviewForm project={project} asset={open.asset} close={close} />}
      {open?.what === 'evidence' && <Evidence project={project} asset={open.asset} close={close} />}
    </>
  )
}
