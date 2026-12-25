import type { Attributes, AttributeValue, CaseStatus, Job, Mark } from './types'

const day = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
const dayTime = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

/** A plain date like "2026-11-02" has no time zone, so it must not be shifted by one. */
export const formatDate = (value: string) => day.format(new Date(value.length === 10 ? `${value}T12:00:00` : value))
export const formatTime = (value: string) => dayTime.format(new Date(value))

/** Today in the user's own time zone, in the form that date fields use. */
export function today(): string {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10)
}

export function formatWait(seconds: number): string {
  if (seconds < 15) return 'a few seconds'
  if (seconds < 90) return `about ${Math.round(seconds / 10) * 10} seconds`
  const minutes = Math.round(seconds / 60)
  return `about ${minutes} ${minutes === 1 ? 'minute' : 'minutes'}`
}

export const STATUS: Record<CaseStatus, string> = { open: 'Open', in_review: 'In review', closed: 'Closed' }

export const METHOD: Record<Job['kind'], string> = {
  generate: 'Drawn from the description',
  seed_reuse: 'One feature changed, same seed',
  inpaint: 'Marked area redrawn',
}

export const isEmpty = (value: AttributeValue | undefined) =>
  value === null || value === undefined || value === '' || (Array.isArray(value) && value.length === 0)

export function describeMark(mark: Mark): string {
  if (!mark.position) return mark.type
  return mark.position.startsWith('near ')
    ? `${mark.type} near the ${mark.position.slice(5)}`
    : `${mark.type} on the ${mark.position}`
}

export function describeValue(value: AttributeValue | undefined): string {
  if (isEmpty(value)) return 'Not described'
  if (Array.isArray(value)) return value.map((v) => (typeof v === 'string' ? v : describeMark(v))).join(', ')
  return String(value)
}

/** The current value of a refinable feature, for example "short curly black". */
export const describeFields = (attributes: Attributes, fields: string[]) =>
  fields
    .map((field) => attributes[field])
    .filter((value) => !isEmpty(value))
    .map(describeValue)
    .join(', ') || 'Not described'

export const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)
