import { createContext, useContext, useEffect, useState } from 'react'
import type { ProjectOut } from './api-types'
import type { Ask } from './dialogs'

export const PAGES = ['Overview', 'Tasks', 'Roadmap', 'Calendar', 'Budget', 'Assets', 'Risks', 'Resources', 'Reviews', 'Decisions', 'Marketing', 'Creators', 'Playtests', 'Issues', 'Feedback', 'Analytics', 'Release', 'Time', 'Settings', 'Archived projects', 'Backups and transfer'] as const
export type PageName = (typeof PAGES)[number]

/** The pages a project can hide (spec §3), with their names in the API. */
export const MODULES: readonly { page: PageName; module: ProjectOut['hidden_modules'][number] }[] = [
  { page: 'Tasks', module: 'tasks' },
  { page: 'Roadmap', module: 'roadmap' },
  { page: 'Calendar', module: 'calendar' },
  { page: 'Budget', module: 'budget' },
  { page: 'Assets', module: 'assets' },
  { page: 'Risks', module: 'risks' },
  { page: 'Resources', module: 'resources' },
  { page: 'Reviews', module: 'reviews' },
  { page: 'Decisions', module: 'decisions' },
  { page: 'Marketing', module: 'marketing' },
  { page: 'Creators', module: 'creators' },
  { page: 'Playtests', module: 'playtests' },
  { page: 'Issues', module: 'issues' },
  { page: 'Feedback', module: 'feedback' },
  { page: 'Analytics', module: 'analytics' },
  { page: 'Release', module: 'release' },
  { page: 'Time', module: 'time' },
]
export const isHidden = (page: PageName, project: ProjectOut | undefined) =>
  MODULES.some(m => m.page === page && project?.hidden_modules.includes(m.module))

export interface AppState {
  /** Counts reloads: views load again when it changes. */
  version: number
  /** Load the project list again, and with it every view. With an id, open that project. */
  reload: (open?: string) => Promise<void>
  /** Show a message, or the message of an error, at the top of the page. */
  notify: (what: unknown) => void
  /** Run an action from a button: an error is shown, never lost. */
  run: (action: () => unknown) => void
  ask: Ask
  setPage: (page: PageName) => void
}

const Context = createContext<AppState | null>(null)
export const AppProvider = Context
export function useApp(): AppState {
  const app = useContext(Context)
  if (!app) throw new Error('useApp is used outside the app')
  return app
}

/** The open project, for the pages that show one. */
export interface ProjectPage {
  project: ProjectOut
}

/** A narrow window, or a wide one at 200% zoom: the menu is above the page then, as in style.css. */
export const NARROW = matchMedia('(max-width: 700px)')

/** Move focus to the page heading: always when forced, otherwise only if the focused control is gone. */
export function focusHeading(force = false) {
  const lost = !document.activeElement || document.activeElement === document.body
  if (!force && (!lost || document.querySelector('dialog[open]'))) return
  const heading = document.querySelector<HTMLElement>('#view h1')
  heading?.focus({ preventScroll: true })
  // Below the menu, the page would otherwise start at the bottom edge of the window.
  if (force) heading?.scrollIntoView({ block: NARROW.matches ? 'start' : 'nearest' })
}

/**
 * Load data when `deps` change or the app reloads. The previous data stays on screen until the new data is
 * there, and an answer that is no longer wanted is dropped, so a slow response never replaces a newer one (D-031).
 */
export function useLoad<T>(load: (signal: AbortSignal) => Promise<T>, deps: unknown[]): T | null {
  const { version, notify } = useApp()
  const [data, setData] = useState<T | null>(null)
  useEffect(() => {
    const c = new AbortController()
    load(c.signal).then(
      d => !c.signal.aborted && setData(d),
      (e: unknown) => !c.signal.aborted && notify(e),
    )
    return () => c.abort()
  }, [version, notify, ...deps])
  useEffect(() => focusHeading(), [data])
  return data
}
