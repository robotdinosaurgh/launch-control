import { call, downloadFile } from './api'
import type { ExpenseOut } from './api-types'
import { type ProjectPage, useLoad } from './app-context'
import { Files } from './files'

/** The receipts of one expense. */
export function Receipts({ project, expense, close }: ProjectPage & { expense: ExpenseOut; close: () => void }) {
  const path = { p: project.id, i: expense.id }
  const loaded = useLoad(
    signal => call('GET /api/v1/projects/{p}/expenses/{i}', { path, signal }),
    [project.id, expense.id],
  )
  return (
    <Files
      id="receipts"
      title="Receipts"
      about={[expense.date, expense.vendor, expense.category].filter(Boolean).join(' · ')}
      noun="receipt"
      empty="No receipts yet."
      list={(loaded ?? expense).receipts}
      addLabel="Add a receipt: PDF, PNG, JPEG, WebP or HEIC"
      accept=".pdf,.png,.jpg,.jpeg,.webp,.heic,.heif"
      removeText="It is taken off this expense. The file itself stays in the data folder and in backups."
      add={body => call('POST /api/v1/projects/{p}/expenses/{i}/receipts', { path, body })}
      remove={async f => {
        const query = { revision: f.revision }
        await call('DELETE /api/v1/projects/{p}/receipts/{i}', { path: { p: project.id, i: f.id }, query })
      }}
      download={f => downloadFile('receipts', project.id, f)}
      close={close}
    />
  )
}
