import { useEffect, useRef, useState } from 'react'
import { call } from './api'
import type { TaskOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { localDay, STATUSES, TaskCards, TaskForm, words } from './tasks'

type Status = TaskOut['status']

/** Filters and the board/list choice are kept per project in this browser: no hidden filters when switching. */
interface View {
  filter: string
  status: Status | ''
  board: boolean
}

function loadView(pid: string): View {
  let v: Partial<Record<keyof View, unknown>> = {}
  try {
    v = (JSON.parse(localStorage.getItem('lc_view:' + pid) ?? '{}') as typeof v | null) ?? {}
  } catch {
    // unreadable: use the defaults
  }
  return {
    filter: typeof v.filter === 'string' ? v.filter : '',
    status: STATUSES.find(s => s === v.status) ?? '',
    board: v.board === true,
  }
}

interface Filters {
  q: string
  status: Status | ''
}

const toQuery = ({ q, status }: Filters) => ({ q: q || undefined, status: status || undefined, today: localDay() })

/** The value once it has stopped changing for a moment, so typing does not send a request per letter. */
export function useSettled(value: string, ms = 150) {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms)
    return () => clearTimeout(timer)
  }, [value, ms])
  return settled
}

interface Pages {
  today: string
  items: TaskOut[]
  next: string | null
  total: number
}

/** Matching tasks, 100 at a time. A reload keeps as many pages as were open; new filters start at the first. */
function useTaskPages(pid: string, filters: Filters) {
  const { notify } = useApp()
  const key = JSON.stringify(filters)
  const opened = useRef({ key, count: 1 })
  const path = { p: pid }
  const loaded = useLoad(
    async signal => {
      if (opened.current.key !== key) opened.current = { key, count: 1 }
      const query = toQuery(filters)
      const out: Pages = { today: query.today, items: [], next: null, total: 0 }
      for (let n = 0; n < opened.current.count; n++) {
        const r = await call('GET /api/v1/projects/{p}/tasks', { path, query: { ...query, cursor: out.next }, signal })
        out.items.push(...r.items)
        out.next = r.next_cursor
        out.total = r.total
        if (!out.next) break
      }
      return out
    },
    [pid, key],
  )
  // Pages added with "Show more" belong to one load; the next load replaces them.
  const [extended, setExtended] = useState<{ from: Pages; pages: Pages } | null>(null)
  const pages = extended && extended.from === loaded ? extended.pages : loaded
  const more = async () => {
    if (!loaded || !pages?.next) return
    const query = { ...toQuery(filters), today: pages.today, cursor: pages.next }
    try {
      const r = await call('GET /api/v1/projects/{p}/tasks', { path, query })
      if (opened.current.key === key) opened.current.count++
      setExtended({
        from: loaded,
        pages: { today: pages.today, items: [...pages.items, ...r.items], next: r.next_cursor, total: r.total },
      })
    } catch (e) {
      notify(e)
    }
  }
  return { pages, more }
}

function MoreButton({ pages, more }: { pages: Pages; more: () => Promise<void> }) {
  const [busy, setBusy] = useState(false)
  return (
    <button
      type="button"
      aria-disabled={busy}
      onClick={() => {
        if (busy) return
        setBusy(true)
        void more().finally(() => setBusy(false))
      }}
    >
      Show more ({pages.items.length} of {pages.total} shown)
    </button>
  )
}

function TaskList({ project, filters }: ProjectPage & { filters: Filters }) {
  const { pages, more } = useTaskPages(project.id, filters)
  if (!pages) return null
  return (
    <>
      <TaskCards tasks={pages.items} project={project} />
      {pages.next && <MoreButton pages={pages} more={more} />}
    </>
  )
}

function Column({ project, status, filters }: ProjectPage & { status: Status; filters: Filters }) {
  const { pages, more } = useTaskPages(project.id, { q: filters.q, status })
  const shown = !filters.status || filters.status === status ? pages : null
  return (
    <section aria-label={words(status)}>
      <h3>
        {words(status)} ({shown?.total ?? 0})
      </h3>
      {shown && <TaskCards tasks={shown.items} project={project} />}
      {shown?.next && <MoreButton pages={shown} more={more} />}
    </section>
  )
}

export function Tasks({ project }: ProjectPage) {
  const [view, setView] = useState(() => loadView(project.id))
  const [adding, setAdding] = useState(false)
  const search = useRef<HTMLInputElement>(null)
  const change = (part: Partial<View>) => {
    const next = { ...view, ...part }
    setView(next)
    localStorage.setItem('lc_view:' + project.id, JSON.stringify(next))
  }
  const filters: Filters = { q: useSettled(view.filter), status: view.status }
  const counts = useLoad(
    async signal => {
      const count = async (query: object) => {
        const o = { path: { p: project.id }, query: { ...query, limit: 1 }, signal }
        return (await call('GET /api/v1/projects/{p}/tasks', o)).total
      }
      const [matching, all] = await Promise.all([count(toQuery(filters)), count({})])
      return { matching, all, active: !!(filters.q || filters.status) }
    },
    [project.id, filters.q, filters.status],
  )
  return (
    <>
      <div className="toolbar">
        <button type="button" onClick={() => setAdding(true)}>
          New task
        </button>
        <button type="button" onClick={() => change({ board: !view.board })}>
          {view.board ? 'List view' : 'Board view'}
        </button>
        <input
          ref={search}
          type="search"
          placeholder="Search titles and notes"
          aria-label="Search tasks"
          maxLength={200}
          value={view.filter}
          onChange={e => change({ filter: e.target.value })}
        />
        <select
          aria-label="Filter by status"
          value={view.status}
          onChange={e => change({ status: e.target.value as Status | '' })}
        >
          {['', ...STATUSES].map(s => (
            <option key={s} value={s}>
              {s ? words(s) : 'All statuses'}
            </option>
          ))}
        </select>
        {(view.filter || view.status) && (
          <button
            type="button"
            onClick={() => {
              change({ filter: '', status: '' })
              search.current?.focus()
            }}
          >
            Clear filters
          </button>
        )}
      </div>
      <p role="status" className={counts?.active ? 'warn' : 'muted'}>
        {counts && `Showing ${counts.matching} of ${counts.all} tasks${counts.active ? ' (filtered)' : ''}`}
      </p>
      <h2 className="unseen">{view.board ? 'Tasks by status' : 'List of tasks'}</h2>
      {view.board ? (
        <div className="board">
          {STATUSES.map(s => (
            <Column key={s} project={project} status={s} filters={filters} />
          ))}
        </div>
      ) : (
        <div>
          <TaskList project={project} filters={filters} />
        </div>
      )}
      {adding && <TaskForm project={project} close={() => setAdding(false)} />}
    </>
  )
}
