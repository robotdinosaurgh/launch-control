import { type ReactNode, useState } from 'react'
import { call } from './api'
import type { BudgetCategory, BudgetOut, ExpenseIn, ExpenseOut } from './api-types'
import { type ProjectPage, useApp, useLoad } from './app-context'
import { Cancelled, type Entered, type Field, FormDialog } from './dialogs'
import { Left, money, Table } from './money'
import { usePages } from './paging'
import { Receipts } from './receipts'
import { Scenario } from './scenario'
import { localDay } from './tasks'
import { useSettled } from './tasks-page'

const entries = (n: number) => `${n} ${n === 1 ? 'entry' : 'entries'}`
const amountLabel = (what: string, b: BudgetOut) =>
  `${what} (${b.currency}, for example ${b.spent.text.includes('.') ? '1250.50' : '1250'})`

interface FormProps extends ProjectPage {
  b: BudgetOut
  close: () => void
}

function BudgetForm({ project, b, close }: FormProps) {
  const fields: Field[] = [
    { name: 'budget', label: amountLabel('Budget: spending is compared with this', b), value: b.budget?.text },
    { name: 'budget_min', label: 'Lowest estimate (a note)', value: b.budget_min?.text },
    { name: 'budget_max', label: 'Highest estimate (a note)', value: b.budget_max?.text },
  ]
  const save = async (v: Entered) => {
    await call('PATCH /api/v1/projects/{p}/budget', {
      path: { p: project.id },
      body: {
        budget: v.text('budget'),
        budget_min: v.text('budget_min'),
        budget_max: v.text('budget_max'),
        revision: b.revision,
      },
    })
  }
  return <FormDialog title="Set budget" fields={fields} save={save} close={close} />
}

function AllocationForm({ project, b, category: c, close }: FormProps & { category?: BudgetCategory }) {
  const { ask, notify } = useApp()
  const existing = c?.allocation_id && c.allocation_revision ? { id: c.allocation_id, revision: c.allocation_revision } : null
  const fields: Field[] = [
    { name: 'category', label: 'Category (expenses with the same category count against it)', value: c?.category },
    { name: 'amount', label: amountLabel('Planned amount', b), value: c?.allocated?.text },
  ]
  const save = async (v: Entered) => {
    const body = { category: v.text('category') ?? '', amount: v.text('amount') ?? '', currency: b.currency }
    const p = project.id
    if (existing) {
      const path = { p, i: existing.id }
      await call('PATCH /api/v1/projects/{p}/allocations/{i}', { path, body: { ...body, revision: existing.revision } })
    } else {
      await call('POST /api/v1/projects/{p}/allocations', { path: { p }, body })
    }
  }
  const archive = async () => {
    if (!existing || !c) return
    const answer = await ask({
      title: `Archive the allocation for “${c.category}”?`,
      text: 'Nothing is planned for this category any more. Its expenses stay and still count. The allocation cannot be brought back in the app yet, but you can make a new one.',
      ok: 'Archive allocation',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/allocations/{i}', {
      path: { p: project.id, i: existing.id },
      query: { revision: existing.revision },
    })
    notify(`Archived the allocation for “${c.category}”.`)
  }
  return (
    <FormDialog
      title={existing ? 'Edit allocation' : 'New allocation'}
      fields={fields}
      save={save}
      close={close}
      other={existing ? { label: 'Archive allocation', action: archive } : undefined}
    />
  )
}

function ExpenseForm({ project, b, expense: e, close }: FormProps & { expense?: ExpenseOut }) {
  const { ask, notify } = useApp()
  const [today] = useState(localDay)
  const fields: Field[] = [
    { name: 'date', label: 'Date', value: e?.date ?? today, type: 'date' },
    {
      name: 'kind',
      label: 'Kind',
      value: e?.kind ?? 'expense',
      type: 'select',
      options: [
        ['expense', 'Expense (money spent)'],
        ['refund', 'Refund (money that came back)'],
      ],
    },
    { name: 'category', label: 'Category', value: e?.category, options: b.categories.map(c => [c.category, c.category]) },
    { name: 'amount', label: amountLabel('Amount', b), value: e?.amount },
    { name: 'vendor', label: 'Vendor', value: e?.vendor },
    { name: 'purpose', label: 'Purpose', value: e?.purpose, type: 'textarea' },
    {
      name: 'excluded',
      label: 'Counting',
      value: e?.excluded ? ['yes'] : [],
      type: 'checks',
      options: [['yes', 'Do not count this against the budget (it is totalled separately)']],
    },
    {
      name: 'original_currency',
      label: `Paid in another currency: which one (blank if paid in ${b.currency})`,
      value: e?.original_currency,
    },
    { name: 'original_amount', label: 'Amount paid in that currency', value: e?.original_amount },
    {
      name: 'conversion_note',
      label: `How you converted it to ${b.currency} (for example the rate and where it is from)`,
      value: e?.conversion_note,
    },
  ]
  const save = async (v: Entered) => {
    const body: ExpenseIn = {
      date: v.text('date') ?? '',
      kind: v.text('kind') === 'refund' ? 'refund' : 'expense',
      category: v.text('category') ?? '',
      amount: v.text('amount') ?? '',
      currency: b.currency,
      vendor: v.text('vendor'),
      purpose: v.text('purpose'),
      excluded: v.list('excluded').includes('yes'),
      original_currency: v.text('original_currency')?.trim().toUpperCase() ?? null,
      original_amount: v.text('original_amount'),
      conversion_note: v.text('conversion_note'),
    }
    const p = project.id
    if (e) {
      const path = { p, i: e.id }
      await call('PATCH /api/v1/projects/{p}/expenses/{i}', { path, body: { ...body, revision: e.revision } })
    } else {
      await call('POST /api/v1/projects/{p}/expenses', { path: { p }, body })
    }
  }
  const archive = async () => {
    if (!e) return
    const answer = await ask({
      title: `Archive this ${e.kind}?`,
      text: `${e.date}, ${e.vendor ?? e.category}, ${money(e.amount, b.currency)}. It no longer counts, and cannot be brought back in the app yet. It stays in backups and exports.`,
      ok: `Archive ${e.kind}`,
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/expenses/{i}', {
      path: { p: project.id, i: e.id },
      query: { revision: e.revision },
    })
    notify(`Archived the ${e.kind} of ${money(e.amount, b.currency)}.`)
  }
  return (
    <FormDialog
      title={e ? `Edit ${e.kind}` : 'New expense'}
      fields={fields}
      save={save}
      close={close}
      other={e && { label: `Archive ${e.kind}`, action: archive }}
    />
  )
}

interface ExpensesProps extends ProjectPage {
  b: BudgetOut
  edit: (e: ExpenseOut) => void
  receipts: (e: ExpenseOut) => void
}

function Expenses({ project, b, edit, receipts }: ExpensesProps) {
  const [search, setSearch] = useState('')
  const [counted, setCounted] = useState<'' | 'counted' | 'excluded'>('')
  const q = useSettled(search)
  const list = usePages<ExpenseOut>(
    (cursor, signal) => {
      const query = { q: q || undefined, excluded: counted ? counted === 'excluded' : undefined, cursor }
      return call('GET /api/v1/projects/{p}/expenses', { path: { p: project.id }, query, signal })
    },
    [project.id, q, counted],
  )
  return (
    <>
      <h2>Expenses</h2>
      <div className="toolbar">
        <input
          type="search"
          placeholder="Search vendor, category, purpose"
          aria-label="Search expenses"
          maxLength={200}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select
          aria-label="Filter expenses"
          value={counted}
          onChange={e => setCounted(e.target.value as typeof counted)}
        >
          <option value="">Counted and excluded</option>
          <option value="counted">Counted only</option>
          <option value="excluded">Excluded only</option>
        </select>
      </div>
      <p role="status" className="muted">
        {list && `Showing ${list.items.length} of ${entries(list.total)}${q || counted ? ' (filtered)' : ''}`}
      </p>
      {list && list.items.length > 0 && (
        <Table label="Expenses" head={['Change', 'Date', 'Amount', 'Vendor', 'Category', 'Purpose']}>
          {list.items.map(e => (
            <tr key={e.id}>
              <td className="buttons">
                <button type="button" aria-label={`Edit ${e.kind}: ${e.date} ${e.vendor ?? e.category}`} onClick={() => edit(e)}>
                  Edit
                </button>
                <button
                  type="button"
                  aria-label={`Receipts (${e.receipts.length}): ${e.date} ${e.vendor ?? e.category}`}
                  onClick={() => receipts(e)}
                >
                  Receipts ({e.receipts.length})
                </button>
              </td>
              <td className="amount">{e.date}</td>
              <td className="amount">
                {e.kind === 'refund' && '-'}
                {money(e.amount, b.currency)}
                {e.kind === 'refund' && <span className="badge">Refund</span>}
                {e.excluded && <span className="badge">Excluded</span>}
                {e.original_currency && e.original_amount && (
                  <small title={e.conversion_note ?? undefined}>Paid {money(e.original_amount, e.original_currency)}</small>
                )}
              </td>
              <td>{e.vendor}</td>
              <td>{e.category}</td>
              <td className="text">{e.purpose}</td>
            </tr>
          ))}
        </Table>
      )}
      {list?.more && (
        <button type="button" onClick={list.more}>
          Show more ({list.items.length} of {list.total} shown)
        </button>
      )}
    </>
  )
}

type Open =
  | { what: 'budget' }
  | { what: 'allocation'; category?: BudgetCategory }
  | { what: 'expense'; expense?: ExpenseOut }
  | { what: 'receipts'; expense: ExpenseOut }

export function Budget({ project }: ProjectPage) {
  const [open, setOpen] = useState<Open | null>(null)
  const [trying, setTrying] = useState(false)
  const b = useLoad(
    signal => call('GET /api/v1/projects/{p}/budget', { path: { p: project.id }, signal }),
    [project.id],
  )
  if (!b) return null
  const show = (text: string) => money(text, b.currency)
  const range = [b.budget_min, b.budget_max].map(x => (x ? show(x.text) : 'open')).join(' to ')
  const form = { project, b, close: () => setOpen(null) }
  const stats: [string, ReactNode, ReactNode][] = [
    ['Budget', b.budget ? show(b.budget.text) : 'Not chosen', (b.budget_min || b.budget_max) && `Estimate ${range}`],
    [
      'Allocated',
      show(b.allocated.text),
      b.unallocated &&
        (b.unallocated.minor < 0 ? (
          <span className="warn">More than the budget by {show(b.unallocated.text.slice(1))}</span>
        ) : (
          `Not allocated yet: ${show(b.unallocated.text)}`
        )),
    ],
    [
      'Spent',
      show(b.spent.text),
      b.refunds.minor > 0
        ? `${show(b.expenses.text)} less ${show(b.refunds.text)} refunds`
        : entries(b.entries),
    ],
    ['Remaining', b.remaining ? <Left amount={b.remaining} currency={b.currency} /> : 'No budget chosen', null],
    ['Excluded', show(b.excluded.text), `${entries(b.excluded_entries)}, not counted`],
  ]
  return (
    <>
      <div className="toolbar">
        <button type="button" onClick={() => setOpen({ what: 'expense' })}>
          New expense
        </button>
        <button type="button" onClick={() => setOpen({ what: 'allocation' })}>
          New allocation
        </button>
        <button type="button" onClick={() => setOpen({ what: 'budget' })}>
          Set budget
        </button>
        <button type="button" aria-expanded={trying} onClick={() => setTrying(!trying)}>
          {trying ? 'Close scenario' : 'Try a scenario'}
        </button>
      </div>
      <div className="stats money">
        {stats.map(([label, value, note]) => (
          <article key={label}>
            <small>{label}</small>
            <strong>{value}</strong>
            <small>{note}</small>
          </article>
        ))}
      </div>
      {trying && <Scenario project={project} b={b} />}
      <h2>Categories</h2>
      {b.categories.length ? (
        <Table label="Categories" head={['Change', 'Category', 'Allocated', 'Spent', 'Remaining', 'Entries']}>
          {b.categories.map(c => (
            <tr key={c.allocation_id ?? c.category}>
              <td>
                <button
                  type="button"
                  aria-label={`${c.allocation_id ? 'Edit allocation' : 'Allocate'}: ${c.category}`}
                  onClick={() => setOpen({ what: 'allocation', category: c })}
                >
                  {c.allocation_id ? 'Edit' : 'Allocate'}
                </button>
              </td>
              <th scope="row">{c.category}</th>
              <td className="amount">{c.allocated ? show(c.allocated.text) : 'Not planned'}</td>
              <td className="amount">{show(c.spent.text)}</td>
              <td className="amount">
                <Left amount={c.remaining} currency={b.currency} />
              </td>
              <td className="amount">{c.entries}</td>
            </tr>
          ))}
        </Table>
      ) : (
        <p>Nothing is planned or spent yet. Add an allocation for what you plan, or an expense for what you paid.</p>
      )}
      <Expenses project={project} b={b} edit={expense => setOpen({ what: 'expense', expense })} receipts={expense => setOpen({ what: 'receipts', expense })} />
      {open?.what === 'receipts' && <Receipts project={project} expense={open.expense} close={form.close} />}
      {open?.what === 'budget' && <BudgetForm {...form} />}
      {open?.what === 'allocation' && <AllocationForm {...form} {...(open.category && { category: open.category })} />}
      {open?.what === 'expense' && <ExpenseForm {...form} {...(open.expense && { expense: open.expense })} />}
    </>
  )
}
