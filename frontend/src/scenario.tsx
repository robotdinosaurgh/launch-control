import { useEffect, useRef, useState } from 'react'
import { ApiError, call, messageOf } from './api'
import type { BudgetOut, ScenarioOut } from './api-types'
import type { ProjectPage } from './app-context'
import { Left, money, Table } from './money'

interface Cost {
  id: number
  category: string
  amount: string
}

/** Try another budget or more costs and see what would remain. The server calculates; nothing is ever saved. */
export function Scenario({ project, b }: ProjectPage & { b: BudgetOut }) {
  const ids = useRef(1)
  const [budget, setBudget] = useState('')
  const [costs, setCosts] = useState<Cost[]>([{ id: 0, category: '', amount: '' }])
  const [error, setError] = useState<{ message: string; fields: string[] } | null>(null)
  // A result is shown only while it answers what is on the screen: not after an input or the real budget changed.
  const [found, setFound] = useState<{ asked: string; from: BudgetOut; result: ScenarioOut } | null>(null)
  const form = useRef<HTMLFormElement>(null)
  const asked = JSON.stringify([budget, costs])
  const latest = useRef(asked)
  latest.current = asked
  const result = found && found.asked === asked && found.from === b ? found.result : null

  useEffect(() => {
    if (error) form.current?.querySelector<HTMLElement>('[aria-invalid]')?.focus()
  }, [error])
  const change = (id: number, part: Partial<Cost>) => setCosts(old => old.map(c => (c.id === id ? { ...c, ...part } : c)))
  const filled = costs.filter(c => c.category.trim() || c.amount.trim()) // blank rows mean nothing
  const bad = (field: string) => error?.fields.includes(field) || undefined
  const calculate = async () => {
    setError(null)
    try {
      const body = { currency: b.currency, budget, costs: filled.map(({ category, amount }) => ({ category, amount })) }
      for (const [n, c] of body.costs.entries()) {
        for (const [field, message] of [
          ['category', 'Enter a category for each cost, or clear its amount'],
          ['amount', 'Enter an amount for each cost, or clear its category'],
        ] as const) {
          if (!c[field].trim()) throw new ApiError(message, 422, message, [`costs.${n}.${field}`])
        }
      }
      const answer = await call('POST /api/v1/projects/{p}/budget/scenario', { path: { p: project.id }, body })
      setFound({ asked, from: b, result: answer })
    } catch (e) {
      if (latest.current === asked) setError({ message: messageOf(e), fields: e instanceof ApiError ? e.fields : [] })
    }
  }
  const show = (m: { text: string } | null) => (m ? money(m.text, b.currency) : 'Not chosen')
  return (
    <section aria-labelledby="scenariotitle" className="panel">
      <h2 id="scenariotitle">Try a scenario</h2>
      <p className="muted">See what would remain with another budget or more costs. Nothing here is saved.</p>
      <form
        ref={form}
        onSubmit={e => {
          e.preventDefault()
          void calculate()
        }}
      >
        <label>
          Budget to try, in {b.currency} (blank for the current one{b.budget ? `, ${show(b.budget)}` : ''})
          <input name="budget" value={budget} aria-invalid={bad('budget')} onChange={e => setBudget(e.target.value)} />
        </label>
        <datalist id="scenario-categories">
          {b.categories.map(c => (
            <option key={c.category} value={c.category} />
          ))}
        </datalist>
        {costs.map((c, row) => {
          const n = filled.indexOf(c)
          return (
            <fieldset key={c.id} className="cost">
              <legend>Cost {row + 1}</legend>
              <label>
                Category
                <input
                  list="scenario-categories"
                  maxLength={100}
                  value={c.category}
                  aria-invalid={bad(`costs.${n}.category`)}
                  onChange={e => change(c.id, { category: e.target.value })}
                />
              </label>
              <label>
                Amount in {b.currency}
                <input
                  value={c.amount}
                  aria-invalid={bad(`costs.${n}.amount`)}
                  onChange={e => change(c.id, { amount: e.target.value })}
                />
              </label>
              <button
                type="button"
                aria-label={`Remove cost ${row + 1}`}
                onClick={() => {
                  setError(null) // its fields are named by position
                  setCosts(old => old.filter(x => x.id !== c.id))
                  form.current?.querySelector<HTMLElement>('#addcost')?.focus()
                }}
              >
                Remove
              </button>
            </fieldset>
          )
        })}
        <p className="warn" role="alert">
          {error?.message}
        </p>
        <div className="toolbar">
          <button>Calculate</button>
          <button
            type="button"
            id="addcost"
            disabled={costs.length >= 50}
            onClick={() => setCosts(old => [...old, { id: ids.current++, category: '', amount: '' }])}
          >
            Add cost
          </button>
        </div>
      </form>
      <div role="status">
        {result && (
          <>
            <Table label="Scenario result" head={['Figure', 'Now', 'In this scenario']}>
              <tr>
                <th scope="row">Budget</th>
                <td className="amount">{show(result.now.budget)}</td>
                <td className="amount">{show(result.then.budget)}</td>
              </tr>
              <tr>
                <th scope="row">Spent</th>
                <td className="amount">{show(result.now.spent)}</td>
                <td className="amount">{show(result.then.spent)}</td>
              </tr>
              {(['remaining', 'free'] as const).map(k => (
                <tr key={k}>
                  <th scope="row">{k === 'free' ? 'Left if every allocation is also used up' : 'Remaining'}</th>
                  <td className="amount">
                    <Left amount={result.now[k]} currency={b.currency} />
                  </td>
                  <td className="amount">
                    <Left amount={result.then[k]} currency={b.currency} />
                  </td>
                </tr>
              ))}
            </Table>
            {result.categories.length > 0 && (
              <Table
                label="Scenario categories"
                head={['Category', 'Remaining then', 'Spent then', 'Spent now', 'Allocated']}
              >
                {result.categories.map(c => (
                  <tr key={c.category}>
                    <th scope="row">{c.category}</th>
                    <td className="amount">
                      <Left amount={c.remaining_then} currency={b.currency} />
                    </td>
                    <td className="amount">{show(c.spent_then)}</td>
                    <td className="amount">{show(c.spent_now)}</td>
                    <td className="amount">{c.allocated ? show(c.allocated) : 'Not planned'}</td>
                  </tr>
                ))}
              </Table>
            )}
          </>
        )}
      </div>
    </section>
  )
}
