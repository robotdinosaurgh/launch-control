import { ApiError, call } from './api'
import type { EventIn, EventOut, EventPatch } from './api-types'
import { type Ask, Cancelled, type Entered, type Field, FormDialog, type Option } from './dialogs'
import { type ProjectPage, useApp } from './app-context'

export const localZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone

type When = Pick<
  EventIn,
  'start_date' | 'end_date' | 'start_local' | 'end_local' | 'timezone' | 'start_fold' | 'end_fold'
>

/**
 * Save a record with times. A time that happens twice, when the clocks go back, is refused by the server until the
 * user says which one is meant: ask, then send the same record again. `folds` has the fields that say which, each
 * with its question.
 */
export async function saveTimed<F extends string, T extends { [K in F]?: 0 | 1 | null }>(
  ask: Ask,
  when: T,
  folds: Record<F, string>,
  send: (when: T) => Promise<unknown>,
) {
  let body = when
  for (;;) {
    try {
      await send(body)
      return
    } catch (e) {
      const which = (Object.keys(folds) as F[]).find(f => e instanceof ApiError && e.fields.includes(f) && body[f] == null)
      if (!which || !(e instanceof ApiError)) throw e
      const answer = await ask({
        title: folds[which],
        text: e.reason + '.',
        ok: 'Use this time',
        input: {
          label: 'Time',
          type: 'select',
          value: '0',
          options: [
            ['0', 'The first, before the clocks go back'],
            ['1', 'The second, after the clocks go back'],
          ],
        },
      })
      if (answer === null) throw new Cancelled()
      body = { ...body, [which]: answer === '1' ? 1 : 0 }
    }
  }
}

export const saveEvent = (ask: Ask, when: When, send: (when: When) => Promise<unknown>) =>
  saveTimed(ask, when, { start_fold: 'Which start time?', end_fold: 'Which end time?' }, send)

export function zones(...extra: (string | null | undefined)[]): Option[] {
  const names = new Set([...Intl.supportedValuesOf('timeZone'), 'UTC', ...extra.filter(z => !!z)] as string[])
  return [...names].sort().map(z => [z, z.replaceAll('_', ' ')])
}

export function EventForm({ project, event: e, close }: ProjectPage & { event?: EventOut; close: () => void }) {
  const { ask, notify } = useApp()
  const [startDay, startTime] = (e?.start_local ?? '').split('T')
  const [endDay, endTime] = (e?.end_local ?? '').split('T')
  const zone = e?.timezone ?? localZone()
  const fields: Field[] = [
    { name: 'title', label: 'Title', value: e?.title },
    { name: 'kind', label: 'Kind (for example Festival or Deadline)', value: e?.kind },
    { name: 'start_date', label: 'Starts on', value: e?.start_date ?? startDay, type: 'date' },
    { name: 'start_local', label: 'Start time (blank for a whole day)', value: startTime, type: 'time' },
    { name: 'end_date', label: 'Ends on (blank for the same day)', value: e?.end_date ?? endDay, type: 'date' },
    { name: 'end_local', label: 'End time', value: endTime, type: 'time' },
    {
      name: 'timezone',
      label: 'Time zone (used only with a start time)',
      value: zone,
      type: 'select',
      options: zones(zone),
    },
    { name: 'notes', label: 'Notes', value: e?.notes, type: 'textarea' },
  ]
  const when = (v: Entered): When => {
    const [day, time, lastDay, endsAt] = ['start_date', 'start_local', 'end_date', 'end_local'].map(v.text)
    const none = { start_date: null, end_date: null, start_local: null, end_local: null, timezone: null }
    const refuse = (message: string, field: string) => new ApiError(message, 422, message, [field])
    if (!day) throw refuse('Enter when the event starts', 'start_date')
    if (!time) {
      if (endsAt) throw refuse('Enter a start time too, or clear the end time', 'start_local')
      return { ...none, start_date: day, end_date: lastDay, start_fold: null, end_fold: null }
    }
    if (lastDay && lastDay !== day && !endsAt) throw refuse('Enter an end time too, or clear the end day', 'end_local')
    const start = `${day}T${time.slice(0, 5)}`
    const end = endsAt ? `${lastDay ?? day}T${endsAt.slice(0, 5)}` : null
    const timezone = v.text('timezone')
    // Which of two equal clock times was meant is known only for the times that did not change.
    const same = timezone === e?.timezone
    return {
      ...none,
      start_local: start,
      end_local: end,
      timezone,
      start_fold: same && start === e?.start_local ? (e.start_fold as 0 | 1 | null) : null,
      end_fold: same && end && end === e?.end_local ? (e.end_fold as 0 | 1 | null) : null,
    }
  }
  const save = async (v: Entered) => {
    const text = { title: v.text('title') ?? '', kind: v.text('kind'), notes: v.text('notes') }
    const p = project.id
    await saveEvent(ask, when(v), w =>
      e
        ? call('PATCH /api/v1/projects/{p}/events/{i}', {
            path: { p, i: e.id },
            body: { ...text, ...w, revision: e.revision } satisfies EventPatch,
          })
        : call('POST /api/v1/projects/{p}/events', { path: { p }, body: { ...text, ...w } }),
    )
  }
  const archive = async () => {
    if (!e) return
    const answer = await ask({
      title: `Archive “${e.title}”?`,
      text: 'It is taken off the calendar and cannot be brought back in the app yet. It stays in backups and exports.',
      ok: 'Archive event',
      cancelFirst: true,
    })
    if (answer === null) throw new Cancelled()
    await call('DELETE /api/v1/projects/{p}/events/{i}', {
      path: { p: project.id, i: e.id },
      query: { revision: e.revision },
    })
    notify(`Archived “${e.title}”.`)
  }
  return (
    <FormDialog
      title={e ? 'Edit event' : 'New event'}
      fields={fields}
      save={save}
      close={close}
      other={e && { label: 'Archive event', action: archive }}
    />
  )
}
