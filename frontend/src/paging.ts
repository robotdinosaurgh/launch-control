import { useState } from 'react'
import { useLoad } from './app-context'

interface Page<T> {
  items: T[]
  next_cursor: string | null
  total: number
}

/** A long list, 100 at a time. `deps` are its filters: new ones start at the first page, a reload keeps the pages open. */
export function usePages<T>(load: (cursor: string | null, signal: AbortSignal) => Promise<Page<T>>, deps: unknown[]) {
  const key = JSON.stringify(deps)
  const [opened, setOpened] = useState({ key, count: 1 })
  const count = opened.key === key ? opened.count : 1
  const list = useLoad(
    async signal => {
      const items: T[] = []
      let next: string | null = null
      let total = 0
      for (let n = 0; n < count && (n === 0 || next); n++) {
        const r: Page<T> = await load(next, signal)
        items.push(...r.items)
        next = r.next_cursor
        total = r.total
      }
      return { items, total, next }
    },
    [key, count],
  )
  return list && { items: list.items, total: list.total, more: list.next ? () => setOpened({ key, count: count + 1 }) : null }
}
