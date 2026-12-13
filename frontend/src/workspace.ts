// Actions on the whole workspace: backup, restore, import.
import { call, toBase64 } from './api'
import type { AppState } from './app-context'

export const attached = (n: number) => `${n} attached file${n === 1 ? '' : 's'}`

export async function makeBackup({ notify, reload }: AppState) {
  const b = await call('POST /api/v1/backups', {})
  const files = b.files ? ` (with ${attached(b.files)})` : ''
  const missing = b.missing_files ? ` Not in it: ${attached(b.missing_files)}, missing or damaged in the data folder.` : ''
  await reload() // the list of backups
  notify(`Backup saved: ${b.filename}${files}${missing}`)
}

/**
 * Restore (GA-9): check the backup in staging, then replace the current data only after the user types RESTORE. The
 * server keeps a rollback backup of the replaced data.
 */
export async function restoreBackup({ ask, notify, reload }: AppState, filename: string) {
  const v = await call('POST /api/v1/restore/preview', { body: { filename } })
  const size = (c: typeof v.counts) =>
    `${c.projects} projects${c.archived_projects ? ` (${c.archived_projects} archived)` : ''}, ${c.tasks} tasks, ${c.milestones} milestones`
  const names = v.projects.map(p => p.name + (p.archived ? ' [archived]' : ''))
  if (v.counts.projects > names.length) names.push(`and ${v.counts.projects - names.length} more`)
  const typed = await ask({
    title: 'Replace all current data?',
    text: [
      `The backup passed its checks${v.upgraded_to ? ` and was upgraded to database v${v.upgraded_to}` : ''}.`,
      '',
      `Backup: ${size(v.counts)}`,
      ...(names.length ? [`Projects in the backup: ${names.join(', ')}`] : []),
      ...(v.files ? [`Attached files: ${v.files}`] : []),
      ...(v.missing_files
        ? [`Warning: ${attached(v.missing_files)} cannot be restored. The backup does not have them, nor does the current data.`]
        : []),
      `Current data: ${size(v.current)}`,
      '',
      'Restoring replaces ALL current data. A rollback backup of the current data is saved first.',
    ].join('\n'),
    ok: 'Restore',
    input: {
      label: 'Type RESTORE to continue',
      required: 'Type RESTORE to continue, or cancel.',
      check: t => (t.trim() === 'RESTORE' ? '' : 'Type RESTORE in capital letters to continue, or cancel.'),
    },
  })
  if (typed === null) return
  const r = await call('POST /api/v1/restore/commit', { body: { restore_id: v.restore_id, confirm: typed.trim() } })
  await reload()
  notify(`Restored ${r.restored}. The replaced data is in ${r.rollback_backup}.`)
}

function chooseFile(): Promise<File | undefined> {
  return new Promise(resolve => {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = '.zip'
    input.onchange = () => resolve(input.files?.[0])
    input.oncancel = () => resolve(undefined)
    input.click()
  })
}

export async function importArchive({ ask, reload }: AppState) {
  const f = await chooseFile()
  if (!f) return
  if (f.size > 8_000_000) throw new Error('ZIP exceeds 8 MB')
  const archive = await toBase64(f)
  const preview = await call('POST /api/v1/imports/preview', { body: { archive } })
  // A duplicate (same content, however it was zipped) opens the existing project unless a copy is asked for.
  let clone = false
  if (preview.duplicate) {
    if (preview.archived) {
      throw new Error(
        'This archive was imported as a project that is now archived. Unarchive it under Archived projects to open it.',
      )
    }
    const answer = await ask({
      title: 'Already imported',
      text: 'This archive is already imported. Import a separate copy, or open the existing project?',
      ok: 'Import a copy',
      cancelFirst: true,
    })
    if (answer === null) return reload(preview.id ?? undefined)
    clone = true
  }
  const c = preview.counts
  const lines = [
    `Import ${c.tasks} tasks, ${c.milestones} gates, ${c.months} months, ${c.recurring_tasks} recurring tasks and ${preview.resources} guides?`,
  ]
  if (preview.warnings.length) {
    lines.push('', 'Warnings:', ...preview.warnings.slice(0, 12).map(w => '- ' + w.message))
    if (preview.warnings.length > 12) lines.push(`- and ${preview.warnings.length - 12} more`)
  }
  if ((await ask({ title: 'Import this archive?', text: lines.join('\n'), ok: 'Import' })) === null) return
  const done = await call('POST /api/v1/imports/commit', { body: { archive, digest: preview.digest, clone } })
  await reload(done.id ?? undefined)
}

const COUNTED: [string, string][] = [
  ['tasks', 'tasks'],
  ['milestones', 'milestones'],
  ['expenses', 'expenses'],
  ['assets', 'assets'],
  ['issues', 'issues'],
  ['feedback', 'feedback reports'],
]

/** A project file (LC-17): send it in parts, show what is in it, and add it as a project of its own when the user agrees. */
export async function importProjectFile({ ask, notify, reload, setPage }: AppState) {
  const f = await chooseFile()
  if (!f) return
  if (!f.size) throw new Error('This file is empty.')
  const up = await call('POST /api/v1/project-imports', { body: { size: f.size } })
  const path = { u: up.upload_id }
  let used = false
  try {
    for (let at = 0; at < f.size; at += up.part_size) {
      if (f.size > up.part_size) notify(`Reading the file: ${Math.floor((100 * at) / f.size)}%`)
      const content = await toBase64(f.slice(at, at + up.part_size))
      await call('POST /api/v1/project-imports/{u}/parts', { path, body: { offset: at, content } })
    }
    notify('Checking the file…')
    const v = await call('POST /api/v1/project-imports/{u}/preview', { path })
    notify('')
    const here = v.exists && `“${v.exists.name}”${v.exists.archived ? ', under Archived projects' : ''}`
    const other = Object.entries(v.counts).reduce((n, [t, c]) => n + (COUNTED.some(([x]) => x === t) ? 0 : c), 0)
    const counted = COUNTED.flatMap(([t, label]) => (v.counts[t] ? `${v.counts[t]} ${label}` : []))
    const answer = await ask({
      title: here ? 'Import a separate copy?' : 'Import this project?',
      text: [
        ...(here ? [`This project is here already: ${here}. The file is not merged with it. You can import it as a separate copy.`, ''] : []),
        `Project: ${v.name}${v.archived ? ' [archived]' : ''}`,
        `Exported: ${v.exported_at.replace('T', ' ').replace('Z', ' UTC')}`,
        `Records, archived ones included: ${[...counted, ...(other ? [`${other} others`] : [])].join(', ') || 'none'}`,
        `Attached files: ${v.files}`,
        ...(v.missing_files ? [`Warning: ${attached(v.missing_files)} of the project cannot be opened after the import. The file does not have them.`] : []),
        ...(v.upgraded_from ? [`The file is from an older Launch Control (database v${v.upgraded_from}) and was updated for this one.`] : []),
        ...(v.timer_running ? ['A timer was running when it was exported. It is still running after the import.'] : []),
        '',
        'A backup is saved first. Your other projects do not change.',
      ].join('\n'),
      ok: here ? 'Import a copy' : 'Import',
      ...(here && {
        input: {
          label: 'Name of the copy',
          value: `${v.name} (copy)`,
          required: 'Enter a name for the copy, or cancel.',
          check: t => (t.trim().length > 500 ? 'The name can have at most 500 characters.' : ''),
        },
      }),
    })
    if (answer === null) return
    notify('Importing…')
    const done = await call('POST /api/v1/project-imports/{u}/commit', {
      path,
      body: { digest: v.digest, as_copy: !!here, name: here ? answer.trim() : null },
    })
    used = true
    if (!done.archived) setPage('Overview')
    await reload(done.archived ? undefined : done.id)
    const name = here ? answer.trim() : v.name
    notify(`Imported “${name}”${done.archived ? '. It is under Archived projects' : ''}. Backup before the import: ${done.backup}`)
  } finally {
    // Its copy on the server is not needed any more. If this fails, the next import or the next start removes it.
    if (!used) await call('DELETE /api/v1/project-imports/{u}', { path }).catch(() => undefined)
  }
}
