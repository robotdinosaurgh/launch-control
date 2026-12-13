import { useState } from 'react'
import { call, messageOf, toBase64 } from './api'
import type { GithubChange, GithubField, GithubNew, GithubPreviewOut, GithubRules } from './api-types'
import { figure, many } from './analytics'
import { type ProjectPage, useApp } from './app-context'
import { STATUSES } from './issues'
import { Table } from './money'
import { words } from './tasks'

type Place = GithubRules['others']
const PLACES: Record<Place, string> = { issue: 'Issue (a defect)', task: 'Task', leave_out: 'Leave out' }
const TYPES: Record<GithubNew['type'], string> = { issue: 'Issue', task: 'Task', milestone: 'Milestone' }
const NAMES: Record<GithubField['name'], string> = { title: 'Title', text: 'Text', status: 'Status', target_date: 'Target day' }
const LISTED = 100
const LONG = 150
const MAX_FILE = 8_000_000
// What the import needs, and no more: the whole answer of GitHub is many times as large.
const KEPT =
  '[.[]|{html_url,number,title,body,state,state_reason,labels:[.labels[].name],milestone,updated_at,closed_at,pull_request}]'
const COMMANDS = [
  `gh api --paginate "repos/OWNER/REPO/issues?state=all&per_page=100" --jq "${KEPT}" > github.json`,
  'gh api --paginate "repos/OWNER/REPO/milestones?state=all&per_page=100" >> github.json',
].join('\n')

const statusName = (type: GithubNew['type'], s: string) => (type === 'issue' ? (STATUSES as Record<string, string>)[s] : undefined) ?? words(s)

/** Every entry can be seen, but thousands are shown only when asked for. */
function Entries<T>({ label, head, list, row }: { label: string; head: string[]; list: T[]; row: (x: T) => React.ReactNode }) {
  const [all, setAll] = useState(false)
  return (
    <>
      <Table label={label} head={head}>
        {(all ? list : list.slice(0, LISTED)).map(row)}
      </Table>
      {!all && list.length > LISTED && (
        <button type="button" onClick={() => setAll(true)}>
          Show all {figure(list.length)}
        </button>
      )}
    </>
  )
}

function Value({ x, of, text }: { x: GithubChange; of: GithubField; text: string | null }) {
  if (text === null) return <span className="muted">Nothing</span>
  if (of.name === 'status') return <>{statusName(x.type, text)}</>
  if (text.length <= LONG) return <>{text}</>
  return (
    <details>
      <summary>{text.slice(0, LONG).trimEnd()}… (show all)</summary>
      {text}
    </details>
  )
}

function Changes({ list, take, setTake }: { list: GithubChange[]; take: Set<string>; setTake: (t: Set<string>) => void }) {
  const toggle = (key: string) => {
    const next = new Set(take)
    if (!next.delete(key)) next.add(key)
    setTake(next)
  }
  return (
    <>
      <h3>Changed on GitHub</h3>
      <p className="muted">
        Tick what to take from GitHub. Everything else stays as it is here, and you are asked again only if it changes on
        GitHub once more. What was changed here too, and every target day, is not ticked in advance.
      </p>
      <Entries
        label="Changed on GitHub"
        head={['Take from GitHub', 'Entry', 'Here', 'On GitHub']}
        list={list.flatMap(x => x.fields.map((f, n) => ({ x, f, n })))}
        row={({ x, f, n }) => {
          const key = `${x.item}:${f.name}`
          return (
            <tr key={key}>
              <td>
                <input
                  type="checkbox"
                  aria-label={`Take from GitHub: ${NAMES[f.name]} of ${x.item} ${x.title}`}
                  checked={take.has(key)}
                  onChange={() => toggle(key)}
                />
              </td>
              <th scope="row" className="text">
                {NAMES[f.name]} of {x.item} {x.title}
                <small>{TYPES[x.type]}</small>
                {f.changed_here && <small className="warn">Conflict: also changed here</small>}
                {n === 0 &&
                  x.notes.map(note => (
                    <small key={note} className="warn">
                      {note}
                    </small>
                  ))}
              </th>
              <td className="text">
                <Value x={x} of={f} text={f.here} />
              </td>
              <td className="text">
                <Value x={x} of={f} text={f.github} />
              </td>
            </tr>
          )
        }}
      />
    </>
  )
}

function Checked({ r, commit }: { r: GithubPreviewOut; commit: (take: string[]) => void }) {
  const [take, setTake] = useState(
    () => new Set(r.changes.flatMap(x => x.fields.filter(f => f.suggested).map(f => `${x.item}:${f.name}`))),
  )
  const actions = [
    r.new.length > 0 && `import ${many(r.new.length, 'new item')}`,
    take.size > 0 && `take ${many(take.size, 'change')}`,
    !take.size && r.changes.length > 0 && 'keep everything else as it is here',
  ].filter(x => x !== false)
  const label = actions.join(' and ')
  return (
    <>
      {r.changes.length > 0 && <Changes list={r.changes} take={take} setTake={setTake} />}
      {r.new.length > 0 && (
        <>
          <h3>New</h3>
          <Entries
            label="New from GitHub"
            head={['GitHub', 'Title', 'Becomes', 'Status', 'Milestone or target day']}
            list={r.new}
            row={x => (
              <tr key={x.item}>
                <td className="amount">{x.item}</td>
                <th scope="row" className="text">
                  {x.title}
                  {x.notes.map(note => (
                    <small key={note} className="warn">
                      {note}
                    </small>
                  ))}
                </th>
                <td>{TYPES[x.type]}</td>
                <td>{statusName(x.type, x.status)}</td>
                <td>{x.milestone ?? x.target_date}</td>
              </tr>
            )}
          />
        </>
      )}
      {r.left_out.length > 0 && (
        <details>
          <summary>Left out ({figure(r.left_out.length)})</summary>
          <Entries
            label="Left out"
            head={['GitHub', 'Title', 'Why']}
            list={r.left_out}
            row={x => (
              <tr key={x.item}>
                <td className="amount">{x.item}</td>
                <th scope="row" className="text">
                  {x.title}
                </th>
                <td className="text">{x.reason}</td>
              </tr>
            )}
          />
        </details>
      )}
      {actions.length === 0 ? (
        <p>There is nothing new to import.</p>
      ) : (
        <div className="toolbar">
          <button type="button" onClick={() => commit([...take])}>
            {label.charAt(0).toUpperCase() + label.slice(1)}
          </button>
        </div>
      )}
    </>
  )
}

interface Choices {
  labels: Record<string, Place>
  others: Place | ''
  milestones: GithubRules['milestones']
  closed: GithubRules['closed']
}
const START: Choices = { labels: {}, others: '', milestones: 'import', closed: 'leave_out' }

/** A file from GitHub, never a connection. Nothing is written before the user has seen each item and each conflict. */
export function GithubImport({ project }: ProjectPage) {
  const { notify, reload } = useApp()
  const path = { p: project.id }
  const [file, setFile] = useState<{ name: string; content: string; first: GithubPreviewOut } | null>(null)
  const [choices, setChoices] = useState<Choices>(START)
  const [found, setFound] = useState<{ asked: Choices; result: GithubPreviewOut } | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  // A check is shown only while it answers what is on the screen.
  const result = found?.asked === choices && found.result.digest ? found.result : null

  const act = async (action: () => Promise<void>) => {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (e) {
      setError(messageOf(e))
    } finally {
      setBusy(false)
    }
  }
  const look = (content: string, rules: GithubRules | null) =>
    call('POST /api/v1/projects/{p}/github-import/preview', { path, body: { content, rules } })
  const clear = () => {
    setFile(null)
    setFound(null)
    setError('')
  }
  const choose = (chosen: File) =>
    act(async () => {
      clear()
      if (chosen.size > MAX_FILE) throw new Error(`“${chosen.name}” is too large (at most 8 MB).`)
      const content = await toBase64(chosen)
      const first = await look(content, null)
      // Only the choices of an earlier import of the same repository are filled in.
      const start = first.rules ? { ...START, ...first.rules } : START
      setFile({ name: chosen.name, content, first })
      setChoices(start)
      setFound({ asked: start, result: first })
    })
  const rules = (): GithubRules => {
    if (!choices.others) throw new Error('Choose what the issues without one of these labels become.')
    return { ...choices, others: choices.others }
  }
  const check = () =>
    act(async () => {
      if (file) setFound({ asked: choices, result: await look(file.content, rules()) })
    })
  const commit = (r: GithubPreviewOut, take: string[]) =>
    act(async () => {
      const body = { content: file?.content ?? '', rules: rules(), digest: r.digest ?? '', take }
      const done = await call('POST /api/v1/projects/{p}/github-import/commit', { path, body })
      const made = [many(done.issues, 'issue'), many(done.tasks, 'task'), many(done.milestones, 'milestone')].join(', ')
      notify(`Imported from ${r.repository}: ${made}; ${many(done.updated, 'item')} updated. Backup before the import: ${done.backup}.`)
      clear()
      await reload()
    })
  const setLabel = (name: string, place: string) => {
    const { [name]: _, ...labels } = choices.labels
    setChoices({ ...choices, labels: place ? { ...labels, [name]: place as Place } : labels })
  }
  const counts = (r: GithubPreviewOut) =>
    [
      `${figure(r.new.length)} new`,
      `${figure(r.changes.length)} changed on GitHub`,
      `${figure(r.unchanged)} the same`,
      ...(r.kept ? [`${figure(r.kept)} changed only here`] : []),
      ...(r.older ? [`${figure(r.older)} older than the last import`] : []),
      `${figure(r.left_out.length)} left out`,
    ].join(', ')
  return (
    <section aria-labelledby="githubtitle" className="panel">
      <h2 id="githubtitle">Import from GitHub</h2>
      <p className="muted">
        Launch Control does not connect to GitHub and never asks for a token. You save a file from GitHub yourself, and it is
        compared with what is here. First you see what happens to each issue and milestone.
      </p>
      <details>
        <summary>How to save the file</summary>
        <p>
          With GitHub’s own program <code>gh</code>, signed in, run these two lines in the Command Prompt (not in PowerShell,
          which can damage the text). Replace OWNER/REPO with the name of your repository. They only read.
        </p>
        <pre className="code" tabIndex={0} aria-label="Commands">
          {COMMANDS}
        </pre>
      </details>
      <label>
        File from GitHub (JSON), at most 8 MB and 5,000 entries
        <input
          type="file"
          accept=".json,application/json"
          onChange={e => {
            const chosen = e.target.files?.[0]
            e.target.value = '' // the same file can be chosen again
            if (chosen) void choose(chosen)
          }}
        />
      </label>
      {file && (
        <form
          aria-label="What the items become"
          onSubmit={e => {
            e.preventDefault()
            void check()
          }}
        >
          <h3>
            {file.first.repository}: {many(file.first.issues, 'issue')} and {many(file.first.milestones, 'milestone')} in “{file.name}”
          </h3>
          {file.first.pull_requests > 0 && <p className="muted">{many(file.first.pull_requests, 'pull request')} in the file will not be imported.</p>}
          <p className="muted">Say what new items become. What was imported before stays what it is.</p>
          <div className="columns">
            {file.first.labels.map(l => (
              <label key={l.name}>
                Label “{l.name}” ({figure(l.issues)})
                <select value={choices.labels[l.name] ?? ''} onChange={e => setLabel(l.name, e.target.value)}>
                  <option value="">No rule for this label</option>
                  {Object.entries(PLACES).map(([v, text]) => (
                    <option key={v} value={v}>
                      {text}
                    </option>
                  ))}
                </select>
              </label>
            ))}
            <label>
              Issues without a rule
              <select value={choices.others} onChange={e => setChoices({ ...choices, others: e.target.value as Place | '' })}>
                <option value="">Choose</option>
                {Object.entries(PLACES).map(([v, text]) => (
                  <option key={v} value={v}>
                    {text}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Milestones
              <select
                value={choices.milestones}
                onChange={e => setChoices({ ...choices, milestones: e.target.value as Choices['milestones'] })}
              >
                <option value="import">Milestone, still to be reviewed</option>
                <option value="leave_out">Leave out</option>
              </select>
            </label>
            <label>
              Closed on GitHub
              <select value={choices.closed} onChange={e => setChoices({ ...choices, closed: e.target.value as Choices['closed'] })}>
                <option value="leave_out">Leave out</option>
                <option value="import">Import too</option>
              </select>
            </label>
          </div>
          <div className="toolbar">
            <button>Check file</button>
            <button type="button" onClick={clear}>
              Cancel import
            </button>
          </div>
        </form>
      )}
      <p className="warn" role="alert">
        {error}
      </p>
      <p role="status">{busy ? 'Working…' : result && `${counts(result)}. Nothing is imported yet.`}</p>
      {result && <Checked key={result.digest} r={result} commit={take => void commit(result, take)} />}
    </section>
  )
}
