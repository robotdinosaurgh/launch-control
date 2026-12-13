import { type ReactNode, useLayoutEffect, useRef, useState } from 'react'
import { messageOf, toBase64 } from './api'
import type { FileIn, FileOut } from './api-types'
import { useApp } from './app-context'

const LIMIT_MB = 8
export const size = (bytes: number) =>
  bytes < 1_000_000 ? `${Math.max(1, Math.round(bytes / 1000))} KB` : `${(bytes / 1_000_000).toFixed(1)} MB`

interface FilesProps {
  id: string
  title: string
  about: string
  /** One file, as in "Remove receipt". */
  noun: string
  empty: string
  list: FileOut[]
  addLabel: string
  accept: string
  removeText: string
  add: (file: FileIn) => Promise<unknown>
  /** May return something more to say than that the file was removed. */
  remove: (f: FileOut) => Promise<string | void>
  download: (f: FileOut) => Promise<string>
  close: () => void
  children?: ReactNode
}

/** The files attached to one record: add, download, remove. Every change is saved at once, so there is nothing to lose. */
export function Files(x: FilesProps) {
  const { ask, reload, run } = useApp()
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = x.id + 'title'
  useLayoutEffect(() => {
    const d = ref.current
    d?.showModal()
    return () => d?.close()
  }, [])

  // Messages stay in this dialog: the page behind it cannot be read while it is open.
  const act = async (action: () => Promise<string | null>) => {
    if (busy) return
    setBusy(true)
    setMessage('')
    try {
      const done = await action()
      if (done !== null) setMessage(done)
    } catch (e) {
      setMessage(messageOf(e))
    } finally {
      setBusy(false)
    }
  }
  const add = (file: File) =>
    act(async () => {
      if (file.size > LIMIT_MB * 1_000_000) throw new Error(`“${file.name}” is too large (at most ${LIMIT_MB} MB).`)
      await x.add({ filename: file.name, content: await toBase64(file) })
      run(() => reload())
      return `Attached “${file.name}”.`
    })
  const remove = (f: FileOut) =>
    act(async () => {
      const answer = await ask({
        title: `Remove “${f.filename}”?`,
        text: x.removeText,
        ok: `Remove ${x.noun}`,
        cancelFirst: true,
      })
      if (answer === null) return null
      const more = await x.remove(f)
      run(() => reload())
      return `Removed “${f.filename}”.${more ? ' ' + more : ''}`
    })
  return (
    <dialog
      ref={ref}
      id={x.id}
      aria-labelledby={titleId}
      onCancel={e => {
        if (e.target !== ref.current) return // cancelling the file chooser is not closing the dialog
        e.preventDefault()
        x.close()
      }}
    >
      <h2 id={titleId}>{x.title}</h2>
      <p className="muted">{x.about}</p>
      {x.list.length === 0 && <p>{x.empty}</p>}
      <ul className="files">
        {x.list.map(f => (
          <li key={f.id}>
            <span>
              {f.filename} <small>{size(f.size_bytes)}</small>
            </span>
            <button
              type="button"
              aria-label={`Download ${f.filename}`}
              onClick={() => void act(async () => `Saved ${await x.download(f)} in your downloads folder.`)}
            >
              Download
            </button>
            <button type="button" aria-label={`Remove ${f.filename}`} onClick={() => void remove(f)}>
              Remove
            </button>
          </li>
        ))}
      </ul>
      <label>
        {x.addLabel}, at most {LIMIT_MB} MB
        <input
          type="file"
          accept={x.accept}
          onChange={e => {
            const file = e.target.files?.[0]
            e.target.value = '' // the same file can be chosen again after an error
            if (file) void add(file)
          }}
        />
      </label>
      <p role="status" className="warn">
        {busy ? 'Working…' : message}
      </p>
      {x.children}
      <footer>
        <button type="button" onClick={x.close}>
          Close
        </button>
      </footer>
    </dialog>
  )
}
