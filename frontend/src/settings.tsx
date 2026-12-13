import { useState } from 'react'
import { isHidden, MODULES, type ProjectPage } from './app-context'
import { ProjectForm } from './projects'

/** The project's own settings (GB-4). Archiving stays on the Overview; nothing is ever deleted (D-033). */
export function Settings({ project: p }: ProjectPage) {
  const [editing, setEditing] = useState(false)
  const months = [p.release_start_month, p.release_end_month]
  const rows: [string, string | number | null][] = [
    ['Project name', p.name],
    ['Studio', p.studio],
    ['Engine', p.engine],
    ['Platforms', p.platforms.join(', ')],
    ['Team size', p.team_size],
    ['Stage', p.stage],
    ['Currency', p.currency],
    ['Release window', months.some(Boolean) ? months.map(m => m ?? 'open').join(' to ') : null],
    ['Preferred release month', p.preferred_release_month],
    ['Planned release day (set on the Roadmap or the Release page)', p.planned_release_date],
    ['Released on', p.actual_release_date],
    ['North star', p.north_star],
    ['Hidden pages', MODULES.filter(m => isHidden(m.page, p)).map(m => m.page).join(', ') || 'None'],
  ]
  return (
    <>
      <button type="button" onClick={() => setEditing(true)}>
        Edit project
      </button>
      <article>
        <dl>
          {rows.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value || 'Not set'}</dd>
            </div>
          ))}
        </dl>
      </article>
      {editing && <ProjectForm project={p} close={() => setEditing(false)} />}
    </>
  )
}
