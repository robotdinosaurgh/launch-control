import { Component, lazy, type ReactNode, StrictMode, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { ApiError, call, callAll, forgetSession, messageOf, startSession } from './api'
import type { ProjectOut } from './api-types'
import { type AppState, AppProvider, focusHeading, isHidden, type PageName, PAGES } from './app-context'
import { Analytics } from './analytics'
import { Assets } from './assets'
import { Risks } from './risks'
import { Budget } from './budget'
import { Creators } from './creators'
import { Decisions } from './decisions'
import { useAsk } from './dialogs'
import { Feedback } from './feedback'
import { Issues } from './issues'
import { Marketing } from './marketing'
import { Roadmap } from './milestones'
import { Playtests } from './playtests'
import { Archived, Overview, ProjectForm } from './projects'
import { ReleasePage } from './release-page'
import { Resources } from './resources'
import { Settings } from './settings'
import { Tasks } from './tasks-page'
import { Time } from './time'
import { Transfer } from './transfer'
import { Reviews } from './weekly'
import { importArchive, makeBackup } from './workspace'
import './style.css'

const Calendar = lazy(() => import('./calendar')) // the largest part of the app, loaded when first opened
const PROJECT_PAGES = { Overview, Tasks, Roadmap, Calendar, Budget, Assets, Risks, Resources, Reviews, Decisions, Marketing, Creators, Playtests, Issues, Feedback, Analytics, Release: ReleasePage, Time, Settings }

function App() {
  const [status, setStatus] = useState<'starting' | 'ready' | 'no session' | 'stopped'>('starting')
  const [projects, setProjects] = useState<ProjectOut[]>([])
  const [pid, setPid] = useState('')
  const [version, setVersion] = useState(0)
  const [chosen, showPage] = useState<PageName>(() => PAGES.find(p => p === localStorage.getItem('lc_page')) ?? 'Overview')
  const [visits, setVisits] = useState(0)
  const [notice, setNotice] = useState('')
  const [adding, setAdding] = useState(false)
  const [ask, askDialog] = useAsk()

  const notify = useCallback((what: unknown) => setNotice(messageOf(what)), [])
  const before = useRef<Element | null>(null) // what had the focus before the Dismiss button
  const run = useCallback((action: () => unknown) => void Promise.resolve().then(action).catch(notify), [notify])
  const setPage = useCallback((p: PageName) => {
    localStorage.setItem('lc_page', p)
    showPage(p)
  }, [])

  // The open project is remembered in this browser, so a page reload stays on it (GA-11b).
  const wanted = useRef(localStorage.getItem('lc_project') ?? '')
  const openProject = useCallback((id: string) => {
    wanted.current = id
    if (id) localStorage.setItem('lc_project', id)
    setPid(id)
  }, [])
  const reloads = useRef(0)
  const reload = useCallback(
    async (open?: string) => {
      const n = ++reloads.current
      if (open) wanted.current = open
      const found = await callAll('GET /api/v1/projects', {})
      if (n !== reloads.current) return // a newer reload started (D-031)
      setProjects(found)
      openProject((found.find(p => p.id === wanted.current) ?? found[0])?.id ?? '')
      setVersion(v => v + 1)
    },
    [openProject],
  )

  const started = useRef(false)
  useEffect(() => {
    if (started.current) return // the startup token works once
    started.current = true
    startSession()
      .then(() => reload())
      .then(
        () => setStatus('ready'),
        (e: unknown) => {
          if (e instanceof ApiError && (e.status === 401 || e.status === 403)) forgetSession()
          notify(e)
          setStatus('no session')
        },
      )
  }, [reload, notify])
  useEffect(() => focusHeading(), [version, status])
  useEffect(() => {
    if (visits) focusHeading(true)
  }, [visits])

  const app = useMemo<AppState>(
    () => ({ version, reload, notify, run, ask, setPage }),
    [version, reload, notify, run, ask, setPage],
  )
  const quit = async () => {
    const answer = await ask({
      title: 'Stop Launch Control?',
      text: 'The server stops and this tab stops working until you start Launch Control again.',
      ok: 'Stop',
      cancelFirst: true,
    })
    if (answer === null) return
    await call('POST /api/v1/shutdown', {})
    forgetSession()
    setStatus('stopped')
  }
  const project = projects.find(p => p.id === pid)
  // The chosen page is remembered across projects; one that hides it shows its Overview instead.
  const page = isHidden(chosen, project) ? 'Overview' : chosen
  // Without the project's name: browsers keep titles in their history.
  useEffect(() => {
    document.title = status === 'ready' ? `${page} · Launch Control` : 'Launch Control'
  }, [page, status])
  if (status === 'stopped') {
    return (
      <main>
        <h1>Launch Control has stopped</h1>
        <p>You can close this tab. To start again, run start.bat.</p>
      </main>
    )
  }
  return (
    <AppProvider value={app}>
      <a
        className="skip"
        href="#view"
        onClick={e => {
          e.preventDefault() // the address does not change: a #hash is read as a startup token
          focusHeading(true)
        }}
      >
        Skip to main content
      </a>
      <header>
        <strong>LAUNCH CONTROL</strong>
        <span>Indie development workspace · Private alpha</span>
      </header>
      <div className="shell">
        <aside>
          <label>
            Project
            <select
              id="projects"
              value={pid}
              onChange={e => {
                setNotice('') // it was about the other project
                openProject(e.target.value)
                run(() => reload())
              }}
            >
              {projects.map(p => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <button type="button" onClick={() => setAdding(true)}>
            New project
          </button>
          <button type="button" onClick={() => run(() => importArchive(app))}>
            Import Phase I ZIP
          </button>
          <nav id="nav" aria-label="Pages">
            {PAGES.filter(p => !isHidden(p, project)).map(p => (
              <button
                key={p}
                type="button"
                aria-current={p === page ? 'page' : undefined}
                onClick={() => {
                  setNotice('')
                  setPage(p)
                  setVisits(v => v + 1)
                }}
              >
                {p}
              </button>
            ))}
          </nav>
          <button type="button" onClick={() => run(() => makeBackup(app))}>
            Create backup
          </button>
          <button type="button" onClick={() => run(quit)}>
            Quit
          </button>
        </aside>
        <main>
          {/* Stays in view while the page scrolls, or the answer to a button further down would not be seen. */}
          <div className={notice ? 'notices said' : 'notices'}>
            <p id="notice" role="status">
              {notice}
            </p>
            {notice && (
              <button
                type="button"
                onFocus={e => {
                  before.current = e.relatedTarget
                }}
                onClick={() => {
                  setNotice('')
                  if (before.current instanceof HTMLElement && before.current.isConnected) before.current.focus()
                  else focusHeading(true)
                }}
              >
                Dismiss
              </button>
            )}
          </div>
          <section id="view" tabIndex={-1}>
            {status === 'no session' && (
              <p>
                No session in this tab. Use the browser tab Launch Control opened, or stop Launch Control and run
                start.bat again.
              </p>
            )}
            {status === 'ready' && (
              <>
                <h1 tabIndex={-1}>{page}</h1>
                {/* Keyed by project: no state of one project is ever carried into another. */}
                <PageView key={page + pid} page={page} project={project} />
              </>
            )}
          </section>
        </main>
      </div>
      {adding && <ProjectForm close={() => setAdding(false)} />}
      {askDialog}
    </AppProvider>
  )
}

function PageView({ page, project }: { page: PageName; project: ProjectOut | undefined }) {
  if (page === 'Archived projects') return <Archived />
  if (page === 'Backups and transfer') return <Transfer />
  if (!project) return <p>Create a project, blank or from a template, or import the Phase I ZIP to begin. A project file or a backup is brought in under Backups and transfer.</p>
  const View = PROJECT_PAGES[page]
  return (
    <>
      <p className="muted">
        {project.name} · {project.studio || 'Independent project'}
      </p>
      <Suspense fallback={<p>Loading…</p>}>
        <View project={project} />
      </Suspense>
    </>
  )
}

/** A defect while drawing shows a message instead of an empty page. Nothing is sent anywhere. */
class Guard extends Component<{ children: ReactNode }, { failed: string | null }> {
  override state: { failed: string | null } = { failed: null }
  static getDerivedStateFromError(e: unknown) {
    return { failed: messageOf(e) }
  }
  override render() {
    if (this.state.failed === null) return this.props.children
    return (
      <main>
        <h1>This page could not be shown</h1>
        <p>Reload the page to continue. Saved data is not affected. Details: {this.state.failed}</p>
      </main>
    )
  }
}

const root = document.getElementById('root')
if (root) {
  createRoot(root).render(
    <StrictMode>
      <Guard>
        <App />
      </Guard>
    </StrictMode>,
  )
}
