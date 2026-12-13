import { useRef, useState } from 'react'
import { call } from './api'
import type { AnalysisOut, AnalysisPreviewOut, FeedbackOut } from './api-types'
import { type ProjectPage, useApp } from './app-context'
import { Cancelled, type Entered, type Field, FormDialog } from './dialogs'

// What an AI makes of a report (LC-14a). The app sends nothing: the user copies the text to an AI and pastes the answer
// back. An answer is shown as a suggestion and changes nothing until the user saves a review.

const DISPOSITIONS: Record<AnalysisOut['disposition'], string> = {
  new: 'not decided',
  used: 'used in your review',
  rejected: 'rejected',
}
const PROGRAMS = ['ChatGPT', 'Claude', 'Copilot', 'Gemini', 'Mistral', 'Ollama']

/** First the words to remove, then the text exactly as the AI gets it, with room for the answer. */
export function AskAi({ project, report: x, close }: ProjectPage & { report: FeedbackOut; close: () => void }) {
  const { ask, notify } = useApp()
  const [words, setWords] = useState(x.author_label ?? '')
  const [sent, setSent] = useState<AnalysisPreviewOut | null>(null)
  // Where a form leads when it closes after its action, instead of back to the page.
  const next = useRef<(() => void) | null>(null)
  const leave = () => {
    const go = next.current ?? close
    next.current = null
    go()
  }
  const path = { p: project.id, i: x.id }
  const remove = (text: string) => text.split('\n').flatMap(w => w.trim() || [])

  if (!sent) {
    const show = async (v: Entered) => {
      const typed = v.text('remove') ?? ''
      const shown = await call('POST /api/v1/projects/{p}/feedback/{i}/analysis-preview', { path, body: { remove: remove(typed) } })
      next.current = () => {
        setWords(typed)
        setSent(shown)
      }
    }
    return (
      <FormDialog
        key="words"
        title="Ask an AI: personal details"
        intro={
          <p className="muted">
            Email and web addresses, names that start with @, phone numbers that start with +, and user folders are taken out
            of the text. Launch Control cannot recognize a name, so enter each one here. The words are not stored.
          </p>
        }
        fields={[{ name: 'remove', label: 'Names and other words to remove (one per line)', value: words, type: 'textarea' }]}
        ok="Show the text"
        save={show}
        close={leave}
      />
    )
  }
  const fields: Field[] = [
    { name: 'sent', label: 'The whole text for the AI, with the report at its end', value: sent.text, type: 'textarea', readOnly: true, copy: true },
    { name: 'provider', label: 'AI you asked', options: PROGRAMS.map(a => [a, a] as const) },
    { name: 'model', label: 'Model, if you know it' },
    { name: 'answer', label: 'Its whole answer', type: 'textarea' },
  ]
  const keep = async (v: Entered) => {
    const body = {
      remove: remove(words),
      digest: sent.digest,
      provider: v.text('provider') ?? '',
      model: v.text('model'),
      answer: v.text('answer') ?? '',
    }
    await call('POST /api/v1/projects/{p}/feedback/{i}/analyses', { path, body })
    notify('Kept the answer as a suggestion. Your review has not changed.')
  }
  const back = async (dirty: boolean) => {
    const text = 'With other words the text changes, so the AI has to be asked again. What you entered here is lost.'
    if (dirty && (await ask({ title: 'Discard the answer?', text, ok: 'Discard answer', cancelFirst: true })) === null) throw new Cancelled()
    next.current = () => setSent(null)
  }
  return (
    <FormDialog
      key="answer"
      title="Ask an AI: text and answer"
      intro={
        <>
          <p className="warn">
            Read the whole text before you give it to an AI: its provider will have it. Launch Control sends nothing itself.
            {x.visibility === 'private' && ' This was written to you in private, so ask yourself whether its author would agree.'}
          </p>
          <p className="muted">
            {sent.removed === 1 ? '1 passage' : `${sent.removed} passages`} removed.
            {sent.not_found.length > 0 && ` Not found, perhaps spelled differently: ${sent.not_found.join(', ')}.`} Characters that
            cannot be seen are written as numbers, such as {'\\u200b'}.
          </p>
          <p>What the AI gets of this report:</p>
          <div className="preview" role="region" aria-label="Report for the AI" tabIndex={0}>
            <pre>{sent.report}</pre>
          </div>
        </>
      }
      fields={fields}
      ok="Check and keep answer"
      save={keep}
      close={leave}
      other={{ label: 'Change the words', action: back }}
    />
  )
}

function Suggestion({ of: a, judged, report, use, reject }: { of: AnalysisOut; judged: string; report: string; use: () => void; reject: () => void }) {
  const by = [a.provider, a.model].filter(Boolean).join(', ')
  return (
    <>
      <p className="muted">
        {by} · {a.created_at} UTC · Confidence: {a.confidence} · Wording {a.prompt_version}
      </p>
      <dl>
        <dt>Summary</dt>
        <dd>{a.summary}</dd>
        <dt>Categories, sentiment and severity</dt>
        <dd>{judged}</dd>
        <dt>Excerpts it is based on</dt>
        <dd>{a.evidence.map(e => `“${e}”`).join('\n')}</dd>
        {a.issue_hypothesis && (
          <>
            <dt>What may be wrong</dt>
            <dd>{a.issue_hypothesis}</dd>
          </>
        )}
        {a.proposed_action && (
          <>
            <dt>Suggested action</dt>
            <dd>{a.proposed_action}</dd>
          </>
        )}
        <dt>Uncertain</dt>
        <dd>{a.uncertainty}</dd>
      </dl>
      <div className="buttons">
        {a.disposition !== 'used' && (
          <button type="button" aria-label={`Use in review, ${by}: ${report}`} onClick={use}>
            Use in review
          </button>
        )}
        {a.disposition === 'new' && (
          <button type="button" aria-label={`Reject, ${by}: ${report}`} onClick={reject}>
            Reject
          </button>
        )}
      </div>
    </>
  )
}

/** The suggestions for one report. Those the user decided on are folded away, but stay. */
export function Suggestions({
  project,
  report: x,
  name,
  judged,
  use,
}: ProjectPage & { report: FeedbackOut; name: string; judged: (a: AnalysisOut) => string; use: (a: AnalysisOut) => void }) {
  const { notify, reload, run } = useApp()
  const reject = (a: AnalysisOut) =>
    run(async () => {
      const path = { p: project.id, i: x.id, a: a.id }
      await call('POST /api/v1/projects/{p}/feedback/{i}/analyses/{a}/reject', { path, body: { revision: a.revision } })
      await reload()
      notify('Rejected the suggestion. It stays with the report.')
    })
  return x.analyses.map(a => (
    <details key={a.id} className="panel" open={a.disposition === 'new'}>
      <summary>Suggestion by an AI: {DISPOSITIONS[a.disposition]}</summary>
      <Suggestion of={a} judged={judged(a)} report={name} use={() => use(a)} reject={() => reject(a)} />
    </details>
  ))
}
