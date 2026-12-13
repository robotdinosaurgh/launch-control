import { useState } from 'react'
import { call } from './api'
import type { CreatorIn, CreatorOut, OutreachOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { Source } from './assets'
import { Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { Table } from './money'
import { usePages } from './paging'
import { localDay } from './tasks'
import { useSettled } from './tasks-page'

// The app only keeps a record of contacts. It never sends anything, to one creator or to many.

type Policy = CreatorOut['ai_policy']
const POLICY: Record<Policy, string> = {
  unknown: 'Unknown',
  accepts: 'Accepts them',
  conditions: 'Has conditions',
  refuses: 'Refuses them',
}
const CHANNELS = ['Contact form', 'Discord', 'Email', 'In person', 'Press kit request', 'Social media message']

export const followUpText = (n: number) =>
  (n === 1 ? 'One creator is due for a follow-up.' : `${n} creators are due for a follow-up.`) +
  ' Launch Control never sends anything: write to each yourself, then record the contact.'

/** Long messages are read in full in the form. */
const short = (text: string | null) => (text && text.length > 200 ? text.slice(0, 200).trimEnd() + '…' : text)

/** A link only when the text is nothing but an address: one with more after it must stay readable. */
const Linked = ({ text }: { text: string }) => (/\s/.test(text) ? text : <Source url={text} />)

function PolicyNote({ creator: x }: { creator: CreatorOut }) {
  return (
    <>
      Games made with AI: <span className={x.ai_policy === 'accepts' ? undefined : 'warn'}>{POLICY[x.ai_policy]}</span>
      {x.ai_policy === 'unknown' && ' (look it up before you write)'}
    </>
  )
}

function CreatorForm({ project, creator: x, close }: ProjectPage & { creator?: CreatorOut; close: () => void }) {
  const { ask, notify } = useApp()
  const p = project.id
  const today = localDay()
  const fields: Field[] = [
    { name: 'name', label: 'Creator', value: x?.name },
    { name: 'platform', label: 'Platform', value: x?.platform, options: ['Blog', 'Instagram', 'Podcast', 'Press', 'TikTok', 'Twitch', 'YouTube'].map((n): Option => [n, n]) },
    { name: 'contact', label: 'Contact (a public address, for example for business mail)', value: x?.contact },
    { name: 'fit_note', label: 'Audience fit (why their audience would like this game)', value: x?.fit_note, type: 'textarea' },
    {
      name: 'ai_policy',
      label: 'What they say about games made with AI',
      value: x?.ai_policy ?? 'unknown',
      type: 'select',
      options: [
        ['unknown', 'Unknown: not found, or not looked up yet'],
        ['accepts', 'Accepts them'],
        ['conditions', 'Has conditions, for example a disclosure'],
        ['refuses', 'Refuses them'],
      ],
    },
    { name: 'policy_source', label: 'Where they say so (an address or a quote), and any conditions', value: x?.policy_source, type: 'textarea' },
    { name: 'policy_checked_date', label: 'Read on', value: x?.policy_checked_date, type: 'date' },
    {
      name: 'opted_out',
      label: 'Opt-out',
      value: x?.opted_out ? ['yes'] : [],
      type: 'checks',
      options: [['yes', 'They do not want to be contacted']],
    },
  ]
  const save = async (v: Entered) => {
    const body = {
      name: v.text('name') ?? '',
      platform: v.text('platform'),
      contact: v.text('contact'),
      fit_note: v.text('fit_note'),
      ai_policy: v.text('ai_policy') as NonNullable<CreatorIn['ai_policy']>,
      policy_source: v.text('policy_source'),
      policy_checked_date: v.text('policy_checked_date'),
      opted_out: v.list('opted_out').includes('yes'),
    }
    if (!x) {
      await call('POST /api/v1/projects/{p}/creators', { path: { p }, query: { today }, body })
      return
    }
    if (x.opted_out && !body.opted_out) {
      const answer = await ask({
        title: `Remove the opt-out of “${x.name}”?`,
        text: 'They asked not to be contacted. Remove this only if it was entered by mistake, or if they told you that they changed their mind.',
        ok: 'Remove opt-out',
        cancelFirst: true,
      })
      if (answer === null) throw new Cancelled()
    }
    const path = { p, i: x.id }
    await call('PATCH /api/v1/projects/{p}/creators/{i}', { path, query: { today }, body: { ...body, revision: x.revision } })
  }
  const archive = async () => {
    if (!x) return
    const n = x.outreach.length
    const answer = await ask({
      title: `Archive “${x.name}”?`,
      text: `The creator leaves the list${n ? `, with ${n === 1 ? 'one contact' : `${n} contacts`}` : ''}. If they asked not to be contacted, do not archive them: enter the opt-out instead. An archived creator cannot be brought back in the app yet. The entry stays in backups and exports.`,
      ok: 'Archive creator',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/creators/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    notify(`Archived “${x.name}”.`)
  }
  return (
    <FormDialog
      title={x ? 'Edit creator' : 'New creator'}
      fields={fields}
      save={save}
      close={close}
      other={x && { label: 'Archive creator', action: archive }}
    />
  )
}

interface ContactFormProps extends ProjectPage {
  creator: CreatorOut
  contact?: OutreachOut
  close: () => void
}

function ContactForm({ project, creator, contact: x, close }: ContactFormProps) {
  const { ask, notify } = useApp()
  const p = project.id
  const today = localDay()
  const fields: Field[] = [
    { name: 'date', label: 'Day of the contact (blank for a draft; you send it yourself)', value: x?.date, type: 'date' },
    { name: 'channel', label: 'Channel', value: x?.channel, options: CHANNELS.map((n): Option => [n, n]) },
    { name: 'message', label: 'Message', value: x?.message, type: 'textarea' },
    { name: 'response', label: 'Response', value: x?.response, type: 'textarea' },
    { name: 'followup_date', label: 'Follow up on (only the latest contact counts)', value: x?.followup_date, type: 'date' },
  ]
  const save = async (v: Entered) => {
    const body = {
      date: v.text('date'),
      channel: v.text('channel'),
      message: v.text('message'),
      response: v.text('response'),
      followup_date: v.text('followup_date'),
    }
    if (x) {
      const path = { p, i: x.id }
      await call('PATCH /api/v1/projects/{p}/outreach/{i}', { path, query: { today }, body: { ...body, revision: x.revision } })
    } else {
      await call('POST /api/v1/projects/{p}/outreach', { path: { p }, query: { today }, body: { ...body, creator_id: creator.id } })
    }
  }
  const archive = async () => {
    if (!x) return
    const answer = await ask({
      title: `Archive this ${x.date ? 'contact' : 'draft'}?`,
      text: 'Do this for an entry made by mistake. It cannot be brought back in the app yet. It stays in backups and exports.',
      ok: 'Archive entry',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/outreach/{i}', { path: { p, i: x.id }, query: { revision: x.revision } })
    notify(`Archived an entry of “${creator.name}”.`)
  }
  return (
    <FormDialog
      title={`${x ? 'Edit contact' : 'New contact'}: ${creator.name}`}
      fields={fields}
      save={save}
      close={close}
      other={x && { label: 'Archive entry', action: archive }}
    />
  )
}

type Filter = '' | 'suggested' | 'follow_up' | 'opted_out' | Policy
type Open = { form: 'creator'; creator?: CreatorOut } | { form: 'contact'; creator: CreatorOut; contact?: OutreachOut }

const only = (filter: Filter) => {
  if (filter === 'suggested') return { suggested: true }
  if (filter === 'follow_up') return { follow_up_due: true }
  if (filter === 'opted_out') return { opted_out: true }
  return { ai_policy: filter || undefined }
}

export function Creators({ project }: ProjectPage) {
  const [open, setOpen] = useState<Open | null>(null)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<Filter>('')
  const q = useSettled(search)
  const path = { p: project.id }
  const today = localDay()
  // The server leaves out everyone who opted out.
  const next = useLoad(
    signal => call('GET /api/v1/projects/{p}/creators', { path, query: { suggested: true, today, limit: 5 }, signal }),
    [project.id],
  )
  const list = usePages<CreatorOut>(
    (cursor, signal) =>
      call('GET /api/v1/projects/{p}/creators', { path, query: { q: q || undefined, ...only(filter), today, cursor }, signal }),
    [project.id, q, filter],
  )
  const close = () => setOpen(null)
  return (
    <>
      <p className="muted">
        Keep track of who might show your game, and of your contacts with them. Launch Control never sends anything: you write
        to each creator yourself.
      </p>
      {!!next?.total && (
        <>
          <h2>Suggested outreach</h2>
          <p className="muted">
            {next.items.length} of {next.total} creators: due follow-ups, then those you have not contacted yet. Nobody who opted
            out is suggested.
          </p>
          <ul aria-label="Suggested outreach">
            {next.items.map(x => (
              <li key={x.id}>
                {x.name} · {x.suggestion === 'follow_up' ? `follow up since ${x.follow_up}` : 'not contacted yet'} ·{' '}
                <PolicyNote creator={x} />
              </li>
            ))}
          </ul>
        </>
      )}
      <h2>Creators</h2>
      <div className="toolbar">
        <button type="button" onClick={() => setOpen({ form: 'creator' })}>
          New creator
        </button>
        <input
          type="search"
          placeholder="Search creators"
          aria-label="Search creators"
          maxLength={200}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select aria-label="Filter creators" value={filter} onChange={e => setFilter(e.target.value as Filter)}>
          <option value="">All creators</option>
          <option value="suggested">Suggested outreach</option>
          <option value="follow_up">Follow-up due</option>
          <option value="opted_out">Opted out</option>
          {Object.entries(POLICY).map(([v, label]) => (
            <option key={v} value={v}>
              AI policy: {label}
            </option>
          ))}
        </select>
      </div>
      <p role="status" className="muted">
        {list && `Showing ${list.items.length} of ${list.total}${q || filter ? ' (filtered)' : ''}`}
      </p>
      {list?.total === 0 && !q && !filter && (
        <p>No creators yet. Add someone whose audience would like this game, and what they say about games made with AI.</p>
      )}
      {list?.items.map(x => (
        <article key={x.id} aria-label={x.name}>
          <h3>
            {x.name}
            {x.opted_out && <span className="badge">Opted out</span>}
            {x.suggestion === 'follow_up' && <span className="badge">Follow-up due</span>}
          </h3>
          <p className="muted">
            {[x.platform, x.last_contact ? `Last contact ${x.last_contact}` : !x.opted_out && 'Not contacted yet', x.follow_up && !x.opted_out && `Follow up on ${x.follow_up}`]
              .filter(Boolean)
              .join(' · ')}
          </p>
          {x.contact && (
            <p>
              Contact: <Linked text={x.contact} />
            </p>
          )}
          {x.fit_note && <pre>{x.fit_note}</pre>}
          <p>
            <PolicyNote creator={x} />
            {x.policy_checked_date && <span className="muted"> · Read on {x.policy_checked_date}</span>}
          </p>
          {x.policy_source && (
            <pre className="muted">
              <Linked text={x.policy_source} />
            </pre>
          )}
          {x.opted_out && <p className="warn">They do not want to be contacted. They are never suggested, and no new contact can be recorded.</p>}
          {x.outreach.length > 0 && (
            <Table label={`Contacts: ${x.name}`} head={['Change', 'Day', 'Channel', 'Message', 'Response', 'Follow up on']}>
              {x.outreach.map(o => (
                <tr key={o.id}>
                  <td className="buttons">
                    <button
                      type="button"
                      aria-label={`Edit contact: ${x.name}, ${o.date ?? 'draft'}`}
                      onClick={() => setOpen({ form: 'contact', creator: x, contact: o })}
                    >
                      Edit
                    </button>
                  </td>
                  <th scope="row" className="amount">
                    {o.date ?? 'Draft, not sent'}
                  </th>
                  <td>{o.channel}</td>
                  <td className="text">{short(o.message)}</td>
                  <td className="text">{short(o.response)}</td>
                  <td className="amount">{o.followup_date}</td>
                </tr>
              ))}
            </Table>
          )}
          <div className="buttons">
            <button type="button" aria-label={`Edit: ${x.name}`} onClick={() => setOpen({ form: 'creator', creator: x })}>
              Edit
            </button>
            {!x.opted_out && (
              <button type="button" aria-label={`New contact: ${x.name}`} onClick={() => setOpen({ form: 'contact', creator: x })}>
                New contact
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
      {open?.form === 'creator' && <CreatorForm project={project} {...(open.creator && { creator: open.creator })} close={close} />}
      {open?.form === 'contact' && (
        <ContactForm project={project} creator={open.creator} {...(open.contact && { contact: open.contact })} close={close} />
      )}
    </>
  )
}
