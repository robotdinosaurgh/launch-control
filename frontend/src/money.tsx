import type { ReactNode } from 'react'
import type { Money } from './api-types'

// The server does all arithmetic on money and sends exact text. The browser only groups the digits: given a string,
// Intl formats it as written, without a floating-point number in between.
export function money(text: string, currency: string) {
  const places = text.split('.')[1]?.length ?? 0
  const format = new Intl.NumberFormat('en', { minimumFractionDigits: places, maximumFractionDigits: places })
  return `${format.format(text as Intl.StringNumericLiteral)} ${currency}`
}

/** An amount still available. Below zero it also says so in words, not only by its sign and colour. */
export function Left({ amount, currency }: { amount: Money | null; currency: string }) {
  if (!amount) return '–'
  if (amount.minor >= 0) return money(amount.text, currency)
  return <span className="warn">{money(amount.text, currency)} (over)</span>
}

/** A table that scrolls by itself in a narrow window, also from the keyboard. Its buttons come first, to stay in view. */
export function Table({ label, head, children }: { label: string; head: string[]; children: ReactNode }) {
  return (
    <div className="scroll" role="region" aria-label={label} tabIndex={0}>
      <table>
        <thead>
          <tr>
            {head.map(h => (
              <th key={h} scope="col">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}
