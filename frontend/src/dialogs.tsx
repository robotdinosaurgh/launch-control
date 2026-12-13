import { memo, useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { ApiError, messageOf } from './api'
import { useApp } from './app-context'
import { Markdown } from './markdown'

export type Option = readonly [value: string, label: string]

interface AskInput {
  label: string
  type?: 'text' | 'textarea' | 'select'
  options?: Option[]
  value?: string
  /** Message when the input is blank. */
  required?: string
  /** A message when the value is not acceptable, or ''. */
  check?: (value: string) => string
}
interface Question {
  title: string
  text?: string
  ok?: string
  input?: AskInput
  /** Destructive questions start with the focus on Cancel (D-024). */
  cancelFirst?: boolean
}
/** Ask in the page (D-024). Resolves to the typed value ('' without an input), or null when cancelled. */
export type Ask = (q: Question) => Promise<string | null>

/** The one question dialog. Always in the page, so it can open above a form. */
export function useAsk(): [Ask, ReactNode] {
  const [open, setOpen] = useState<(Question & { id: number; resolve: (v: string | null) => void }) | null>(null)
  const count = useRef(0)
  const ask = useCallback<Ask>(
    q => new Promise(resolve => setOpen({ ...q, id: ++count.current, resolve })),
    [],
  )
  const finish = (v: string | null) => {
    open?.resolve(v)
    setOpen(null)
  }
  const ref = useRef<HTMLDialogElement>(null)
  useLayoutEffect(() => {
    const d = ref.current
    if (!open || !d) return
    d.showModal()
    const first = open.input ? '[name=value]' : open.cancelFirst ? '#askcancel' : '#askok'
    d.querySelector<HTMLElement>(first)?.focus()
    return () => d.close()
  }, [open])
  return [
    ask,
    <dialog
      ref={ref}
      id="ask"
      aria-labelledby="asktitle"
      onCancel={e => {
        e.preventDefault()
        finish(null)
      }}
    >
      {open && <AskForm key={open.id} q={open} finish={finish} />}
    </dialog>,
  ]
}

function AskForm({ q, finish }: { q: Question; finish: (v: string | null) => void }) {
  const [value, setValue] = useState(q.input?.value ?? '')
  const [problem, setProblem] = useState('')
  const field = useRef<HTMLElement>(null)
  const { input } = q
  const shared = {
    name: 'value',
    value,
    'aria-required': input?.required ? true : undefined,
    'aria-invalid': problem ? true : undefined,
    'aria-describedby': problem ? 'askerror' : undefined,
    onChange: (e: { target: { value: string } }) => setValue(e.target.value),
  }
  return (
    <form
      id="askform"
      onSubmit={e => {
        e.preventDefault()
        const found = input?.required && !value.trim() ? input.required : (input?.check?.(value) ?? '')
        if (!found) return finish(value)
        setProblem(found)
        field.current?.focus()
      }}
    >
      <h2 id="asktitle">{q.title}</h2>
      <div id="askbody">
        {(q.text ?? '').split('\n\n').map((para, i) => para && <p key={i}>{para}</p>)}
        {input && (
          <label>
            {input.label}
            {input.type === 'textarea' ? (
              <textarea ref={field as React.Ref<HTMLTextAreaElement>} {...shared} />
            ) : input.type === 'select' ? (
              <select ref={field as React.Ref<HTMLSelectElement>} {...shared}>
                {input.options?.map(([v, t]) => (
                  <option key={v} value={v}>
                    {t}
                  </option>
                ))}
              </select>
            ) : (
              <input ref={field as React.Ref<HTMLInputElement>} {...shared} />
            )}
          </label>
        )}
      </div>
      <p id="askerror" className="warn" role="alert">
        {problem}
      </p>
      <footer>
        <button type="button" id="askcancel" onClick={() => finish(null)}>
          Cancel
        </button>
        <button id="askok">{q.ok ?? 'OK'}</button>
      </footer>
    </form>
  )
}

/** Thrown by a save that the user cancelled in a follow-up question: the form stays open, without an error. */
export class Cancelled extends Error {}

export interface Field {
  name: string
  label: string
  type?: 'text' | 'date' | 'time' | 'month' | 'number' | 'textarea' | 'markdown' | 'select' | 'multi' | 'checks'
  value?: string | number | null | readonly string[]
  /** The choices. For a text field these are only suggestions: anything can be typed. */
  options?: Option[]
  /** A textarea that only shows its text. It can be focused and copied from. */
  readOnly?: boolean
  /** With a button that copies the text. */
  copy?: boolean
}
type Value = string | string[]

/** What was entered. A blank text or number is null, which clears the stored value. */
export interface Entered {
  text: (name: string) => string | null
  number: (name: string) => number | null
  list: (name: string) => string[]
}
const entered = (values: Record<string, Value>): Entered => {
  const text = (name: string) => {
    const v = values[name]
    return typeof v === 'string' && v !== '' ? v : null
  }
  return {
    text,
    number: name => (text(name) === null ? null : Number(text(name))),
    list: name => {
      const v = values[name]
      return Array.isArray(v) ? v : []
    },
  }
}
const start = (f: Field): Value =>
  f.type === 'multi' || f.type === 'checks' ? [...((f.value as string[] | undefined) ?? [])].sort() : String(f.value ?? '')

/** Values are kept by name, so options that arrive after the form opens do not disturb what was entered. */
export function FormDialog({
  title,
  fields,
  save,
  close,
  other,
  intro,
  ok = 'Save',
}: {
  title: string
  fields: Field[]
  /** May return the id of a project to open. */
  save: (values: Entered) => Promise<string | void>
  close: () => void
  /** Another action on the same record. Its errors show in the form, like those of a save. It is told whether something
   *  was entered that it would lose. */
  other?: { label: string; action: (dirty: boolean) => Promise<void> } | undefined
  /** What to know before filling in the form. */
  intro?: ReactNode
  /** The button that calls save. */
  ok?: string
}) {
  const { ask, run, reload } = useApp()
  const [initial] = useState(() => Object.fromEntries(fields.map(f => [f.name, start(f)])))
  const [values, setValues] = useState<Record<string, Value>>(initial)
  const [error, setError] = useState<{ message: string; fields: string[] } | null>(null)
  const ref = useRef<HTMLDialogElement>(null)
  const saving = useRef(false)
  const dirty = JSON.stringify(values) !== JSON.stringify(initial)

  useLayoutEffect(() => {
    const d = ref.current
    d?.showModal()
    return () => d?.close() // before the element goes, so the browser gives the focus back
  }, [])
  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
  useEffect(() => {
    // Errors stay in the form, next to the input that caused them, so nothing typed is lost.
    if (!error) return
    const bad = ref.current?.querySelector<HTMLElement>('#fields [aria-invalid]')
    ;(bad ?? ref.current?.querySelector<HTMLElement>('#formerror'))?.focus()
  }, [error])

  const change = useCallback((name: string, v: Value) => setValues(old => ({ ...old, [name]: v })), [])
  const cancel = () =>
    run(async () => {
      if (dirty) {
        const text = 'The changes in this form are not saved.'
        if ((await ask({ title: 'Discard changes?', text, ok: 'Discard changes', cancelFirst: true })) === null) return
      }
      close()
    })
  const submit = async (action: () => Promise<string | void>) => {
    if (saving.current) return // a second Enter must not save twice
    saving.current = true
    setError(null)
    try {
      const open = await action()
      close()
      run(() => reload(open ?? undefined)) // the save is done: a failed refresh is a notice, not a form error
    } catch (e) {
      if (!(e instanceof Cancelled)) setError({ message: messageOf(e), fields: e instanceof ApiError ? e.fields : [] })
    } finally {
      saving.current = false
    }
  }
  return (
    <dialog
      ref={ref}
      id="dialog"
      aria-labelledby="formtitle"
      onCancel={e => {
        e.preventDefault() // Escape: same check as Cancel
        cancel()
      }}
    >
      <form
        id="form"
        onSubmit={e => {
          e.preventDefault()
          void submit(() => save(entered(values)))
        }}
      >
        <h2 id="formtitle">{title}</h2>
        <p id="formerror" className="warn" role="alert" tabIndex={-1}>
          {error?.message}
        </p>
        {intro}
        <div id="fields">
          {fields.map(f => (
            <FieldInput
              key={f.name}
              name={f.name}
              label={f.label}
              type={f.type ?? 'text'}
              options={f.options}
              value={values[f.name] ?? ''}
              invalid={!!error?.fields.includes(f.name)}
              readOnly={f.readOnly}
              copy={f.copy}
              change={change}
            />
          ))}
        </div>
        <footer>
          {other && (
            <button type="button" id="other" onClick={() => void submit(() => other.action(dirty))}>
              {other.label}
            </button>
          )}
          <button type="button" id="cancel" onClick={cancel}>
            Cancel
          </button>
          <button>{ok}</button>
        </footer>
      </form>
    </dialog>
  )
}

/** Memoised: typing in one field must not redraw a list of every task in another. */
const FieldInput = memo(function FieldInput(p: {
  name: string
  label: string
  type: NonNullable<Field['type']>
  options: Option[] | undefined
  value: Value
  invalid: boolean
  readOnly: boolean | undefined
  copy: boolean | undefined
  change: (name: string, v: Value) => void
}) {
  const { name, type, value } = p
  const shared = { name, 'aria-invalid': p.invalid || undefined, 'aria-describedby': p.invalid ? 'formerror' : undefined }
  const set = (e: { target: { value: string } }) => p.change(name, e.target.value)
  if (type === 'markdown') return <MarkdownInput {...shared} label={p.label} value={String(value)} onChange={set} />
  if (type === 'checks') {
    const chosen = Array.isArray(value) ? value : []
    return (
      <fieldset>
        <legend>{p.label}</legend>
        {p.options?.map(([v, t]) => (
          <label key={v}>
            <input
              {...shared}
              type="checkbox"
              value={v}
              checked={chosen.includes(v)}
              onChange={e => p.change(name, [...chosen.filter(x => x !== v), ...(e.target.checked ? [v] : [])].sort())}
            />
            {t}
          </label>
        ))}
      </fieldset>
    )
  }
  if (p.copy) return <CopyText label={p.label} name={name} value={String(value)} />
  return (
    <label>
      {p.label}
      {type === 'textarea' ? (
        <textarea {...shared} value={value} readOnly={p.readOnly} onChange={set} />
      ) : type === 'select' || type === 'multi' ? (
        <select
          {...shared}
          multiple={type === 'multi'}
          value={value}
          onChange={e =>
            type === 'multi' ? p.change(name, [...e.target.selectedOptions].map(o => o.value).sort()) : set(e)
          }
        >
          {p.options?.map(([v, t]) => (
            <option key={v} value={v}>
              {t}
            </option>
          ))}
        </select>
      ) : (
        <>
          <input {...shared} type={type} list={p.options && `${name}-options`} value={value} onChange={set} />
          {p.options && (
            <datalist id={`${name}-options`}>
              {p.options.map(([v]) => (
                <option key={v} value={v} />
              ))}
            </datalist>
          )}
        </>
      )}
    </label>
  )
})

/** A text to take to another program, exactly as it is. */
function CopyText({ label, name, value }: { label: string; name: string; value: string }) {
  const [said, setSaid] = useState('')
  const field = useRef<HTMLTextAreaElement>(null)
  const copy = () =>
    navigator.clipboard.writeText(value).then(
      () => setSaid('Copied.'),
      () => {
        field.current?.select()
        setSaid('The browser did not allow it. The text is selected: press Ctrl+C.')
      },
    )
  return (
    <div>
      <label>
        {label}
        <textarea ref={field} className="long" name={name} value={value} readOnly />
      </label>
      <button type="button" onClick={() => void copy()}>
        Copy text
      </button>{' '}
      <span role="status">{said}</span>
    </div>
  )
}

/** Markdown as typed, or a preview of it. The preview is never saved: it only shows what is in the field. */
function MarkdownInput({
  label,
  value,
  ...rest
}: {
  label: string
  name: string
  value: string
  'aria-invalid': true | undefined
  'aria-describedby': string | undefined
  onChange: (e: { target: { value: string } }) => void
}) {
  const [preview, setPreview] = useState(false)
  return (
    <div>
      <label hidden={preview}>
        {label}
        <textarea className="long" spellCheck value={value} {...rest} />
      </label>
      {preview && (
        <div className="preview" role="region" aria-label="Preview" tabIndex={0}>
          {value.trim() ? <Markdown text={value} /> : <p className="muted">Nothing to show yet.</p>}
        </div>
      )}
      <button type="button" aria-pressed={preview} onClick={() => setPreview(!preview)}>
        Preview
      </button>
    </div>
  )
}
