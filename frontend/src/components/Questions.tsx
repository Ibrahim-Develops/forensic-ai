import { useState } from 'react'
import type { Schema, Unclear } from '../lib/types'

interface Props {
  schema: Schema
  missing: string[]
  onActive: (feature: string | null) => void
  /** Without it the questions are only listed. */
  onAnswer?: (feature: string) => void
}

/** What the investigator should still ask the witness (FR-DESC-03). Important features come first. */
export function Questions({ schema, missing, onActive, onAnswer }: Props) {
  const [all, setAll] = useState(false)
  const features = missing.flatMap((key) => schema.features.find((f) => f.key === key) ?? [])
  const core = features.filter((f) => f.core)
  const shown = all ? features : core.slice(0, 5)
  const hidden = features.length - shown.length

  if (features.length === 0) return <p className="text-good">Every feature is described.</p>
  return (
    <>
      {core.length === 0 && !all && <p className="text-good">All important features are described.</p>}
      <ul>
        {shown.map((f) => (
          <li key={f.key} className="border-b border-rule last:border-0" onMouseEnter={() => onActive(f.key)} onMouseLeave={() => onActive(null)}>
            {onAnswer ? (
              <button
                type="button"
                className="group flex w-full items-baseline justify-between gap-3 py-2 text-left"
                onClick={() => onAnswer(f.key)}
                onFocus={() => onActive(f.key)}
                onBlur={() => onActive(null)}
              >
                <span>{f.question}</span>
                <span className="link shrink-0 text-sm group-hover:decoration-ink">Answer</span>
              </button>
            ) : (
              <p className="py-2">{f.question}</p>
            )}
          </li>
        ))}
      </ul>
      {(hidden > 0 || all) && (
        <button type="button" className="link mt-2 text-sm" onClick={() => setAll(!all)}>
          {all ? 'Show fewer' : `${hidden} more ${hidden === 1 ? 'detail' : 'details'} would help`}
        </button>
      )}
    </>
  )
}

/** Words that could mean several things, or nothing that can be drawn. */
export function UnclearList({ items }: { items: Unclear[] }) {
  if (items.length === 0) return null
  return (
    <ul className="space-y-2" aria-label="Unclear details">
      {items.map((item) => (
        <li key={item.message} className="border-l-4 border-marker bg-marker-pale px-3 py-2">{item.message}</li>
      ))}
    </ul>
  )
}
