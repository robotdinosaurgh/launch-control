import { call, callAll } from './api'
import type { BackupOut } from './api-types'
import { useApp, useLoad } from './app-context'
import { size } from './files'
import { Table } from './money'
import { importProjectFile, restoreBackup } from './workspace'

const KINDS: Record<string, string> = {
  manual: 'Made by you',
  daily: 'Daily',
  'pre-migration': 'Before an update of the database',
  'pre-import': 'Before an import',
  'pre-restore': 'Before a restore',
}
const when = (b: BackupOut) => b.created_local.replace('T', ' ')

/** Backups of the whole workspace, and bringing in one project from a file (LC-17). Works without any project. */
export function Transfer() {
  const app = useApp()
  const d = useLoad(
    async signal => ({
      backups: await callAll('GET /api/v1/backups', { signal }),
      storage: await call('GET /api/v1/storage', { signal }),
    }),
    [],
  )
  if (!d) return <p>Loading…</p>
  const bytes = d.backups.reduce((sum, b) => sum + b.size, 0)
  return (
    <>
      <h2>Move one project</h2>
      <p>
        <strong>Export project</strong> on the Overview of a project saves it as a file, which can be imported here, on this
        computer or another one. An import only adds a project. It never changes or replaces one you have.
      </p>
      <button type="button" onClick={() => app.run(() => importProjectFile(app))}>
        Import project file
      </button>
      <h2>Backups</h2>
      <p>
        A backup has the whole workspace: all projects and their attached files. <strong>Create backup</strong> in the sidebar
        makes one now. Restoring one replaces everything, after a check and your confirmation.
      </p>
      {d.backups.length === 0 ? (
        <p>No backups yet.</p>
      ) : (
        <>
          <p className="muted">
            {d.backups.length} {d.backups.length === 1 ? 'backup' : 'backups'}, {size(bytes)} in total, the newest first. Launch
            Control only deletes old daily ones.
          </p>
          <Table label="Backups" head={['Action', 'Made', 'Kind', 'Size', 'File']}>
            {d.backups.map(b => (
              <tr key={b.filename}>
                <td className="buttons">
                  <button
                    type="button"
                    aria-label={`Restore the backup of ${when(b)}, ${b.filename}`}
                    onClick={() => app.run(() => restoreBackup(app, b.filename))}
                  >
                    Restore
                  </button>
                </td>
                <td className="amount">{when(b)}</td>
                <td>{KINDS[b.kind] ?? b.kind}</td>
                <td className="amount">{size(b.size)}</td>
                <td className="text">{b.filename}</td>
              </tr>
            ))}
          </Table>
        </>
      )}
      <h2>Where the data is</h2>
      <p>
        To move the whole workspace to another computer, copy a backup into the backups folder there, with its name
        unchanged. It then appears in the list there. Copies on another disk also protect you if this one fails.
      </p>
      <dl>
        <dt>Backups folder</dt>
        <dd>{d.storage.backups_folder}</dd>
        <dt>Data folder</dt>
        <dd>{d.storage.data_folder}</dd>
        <dt>Database version</dt>
        <dd>{d.storage.database_version}</dd>
      </dl>
    </>
  )
}
