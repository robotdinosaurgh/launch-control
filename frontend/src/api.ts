import type { ErrorOut, FileOut, Routes } from './api-types'

// The per-run CSRF value lives in localStorage, which is scoped to this origin (including the port), so reloads
// and new tabs keep working. The cookie alone never grants access (GA-4).
const CSRF_KEY = 'lc_csrf'
let csrf = ''

/** A refused request. `fields` names the inputs the server refused; `reason` is its message alone. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly reason = message,
    readonly fields: string[] = [],
  ) {
    super(message)
  }
}

export const messageOf = (e: unknown) => (e instanceof Error ? e.message : String(e))

async function refused(r: Response): Promise<ApiError> {
  const j = (await r.json().catch(() => null)) as Partial<ErrorOut> | null
  const reason = typeof j?.message === 'string' ? j.message : `Request failed (HTTP ${r.status})`
  const found = Array.isArray(j?.field_errors) ? j.field_errors : []
  const extra = found.filter(f => f.message !== reason).map(f => `${f.field.replaceAll('_', ' ')}: ${f.message}`)
  const ref = j?.request_id ? ` (ref ${j.request_id})` : ''
  return new ApiError(
    reason + (extra.length ? ': ' + extra.join('; ') : '') + ref,
    r.status,
    reason,
    found.map(f => f.field),
  )
}

type Key = keyof Routes
type Part<K extends Key, N extends 'path' | 'query' | 'body'> = Routes[K][N] extends undefined
  ? { [P in N]?: undefined }
  : { [P in N]: Routes[K][N] }
// Every query parameter is optional, except where the route marks one as required.
type QueryPart<K extends Key> = Routes[K]['query'] extends undefined
  ? { query?: undefined }
  : Partial<Routes[K]['query']> extends Routes[K]['query']
    ? { query?: Routes[K]['query'] }
    : { query: Routes[K]['query'] }
export type Options<K extends Key> = Part<K, 'path'> & Part<K, 'body'> & QueryPart<K> & { signal?: AbortSignal }

async function send(key: string, o: { path?: object; query?: object; body?: unknown; signal?: AbortSignal }) {
  const [method = 'GET', template = ''] = key.split(' ')
  const path = template.replace(/\{(\w+)\}/g, (_, name: string) =>
    encodeURIComponent(String((o.path as Record<string, unknown> | undefined)?.[name])),
  )
  const query = new URLSearchParams()
  for (const [k, v] of Object.entries(o.query ?? {})) if (v !== undefined && v !== null) query.set(k, String(v))
  const r = await fetch(path + (query.size ? '?' + query : ''), {
    method,
    headers: { 'Content-Type': 'application/json', 'X-CSRF': csrf },
    body: method === 'GET' || method === 'DELETE' ? null : JSON.stringify(o.body ?? {}),
    signal: o.signal ?? null,
  })
  if (!r.ok) throw await refused(r)
  return r
}

/** Call one API operation, named as in docs/openapi.json; parameters and result are typed from it. */
export async function call<K extends Key>(key: K, options: Options<K>): Promise<Routes[K]['response']> {
  const r = await send(key, options)
  const j: unknown = await r.json().catch(() => null)
  if (j === null) throw new Error('Unexpected response from the server')
  return j as Routes[K]['response']
}

type ListKey = { [K in Key]: Routes[K]['response'] extends { items: unknown[]; next_cursor: string | null } ? K : never }[Key]
type Item<K extends ListKey> = Routes[K]['response'] extends { items: (infer T)[] } ? T : never

/** Every item of a paginated list. For lists that are short, or that a control must show whole. */
export async function callAll<K extends ListKey>(key: K, options: Options<K>): Promise<Item<K>[]> {
  const items: Item<K>[] = []
  let cursor: string | null = null
  do {
    const r: Routes[ListKey]['response'] = await call(key, {
      ...options,
      query: { ...options.query, cursor, limit: 100 },
    } as Options<K>)
    items.push(...(r.items as Item<K>[]))
    cursor = r.next_cursor
  } while (cursor)
  return items
}

/** Save a response as a file: the API needs the CSRF header, so a plain link cannot download it. */
async function saveFile(r: Response, name: string): Promise<string> {
  const url = URL.createObjectURL(await r.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.append(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
  return name
}

/** Save text exactly as it is, as a file. */
export const saveText = (text: string, name: string) => saveFile(new Response(text), name)

const nameOf = (r: Response) => /filename="([^"]+)"/.exec(r.headers.get('Content-Disposition') ?? '')?.[1]

/** Download a project as readable JSON (GA-10). */
export async function downloadExport(id: string): Promise<string> {
  const r = await send('GET /api/v1/exports/{p}', { path: { p: id } })
  return saveFile(r, nameOf(r) ?? 'launch-control-project.json')
}

/** Download a project as a file that can be imported again (LC-17). `files` are in it, `missing` could not be. */
export async function downloadProjectFile(id: string, withFiles: boolean) {
  const r = await send('GET /api/v1/exports/{p}/file', { path: { p: id }, query: { with_files: withFiles } })
  const count = (header: string) => Number(r.headers.get(header) ?? 0)
  const [files, missing] = [count('X-Attached-Files'), count('X-Missing-Files')]
  return { name: await saveFile(r, nameOf(r) ?? 'project.launchcontrol.zip'), files, missing }
}

/** Download an attached file. */
export async function downloadFile(from: 'receipts' | 'evidence' | 'resource-files' | 'issue-files', p: string, f: FileOut): Promise<string> {
  const r = await send(`GET /api/v1/projects/{p}/${from}/{i}`, { path: { p, i: f.id } })
  return saveFile(r, f.filename)
}

/** A chosen file, or a part of one, as the API takes it. */
export async function toBase64(file: Blob): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer())
  let raw = ''
  for (let i = 0; i < bytes.length; i += 8192) raw += String.fromCharCode(...bytes.subarray(i, i + 8192))
  return btoa(raw)
}

/** Exchange the one-time startup token in the address, or reuse this browser's session. */
export async function startSession() {
  const token = location.hash.slice(1)
  csrf = localStorage.getItem(CSRF_KEY) ?? ''
  if (!token) return
  history.replaceState(null, '', '/')
  try {
    csrf = (await call('POST /api/session', { body: { token } })).csrf
    localStorage.setItem(CSRF_KEY, csrf)
  } catch (e) {
    if (!csrf) throw e // a used startup link still works in a browser that already has a session
  }
}

export const forgetSession = () => localStorage.removeItem(CSRF_KEY)
