import { useEffect } from 'react'
import { capital, isEmpty } from '../lib/format'
import type { Attributes, Schema } from '../lib/types'
import { FeatureRow } from './AttributeEditor'
import { Button } from './ui'

interface Props {
  schema: Schema
  value: Attributes
  onChange: (next: Attributes) => void
  /** 0 is the opening talk, 1..n the features, n+1 the read-back. */
  step: number
  onStep: (step: number) => void
  onActive?: (feature: string | null) => void
}

const BALD_HAS_NO = ['hair_type', 'hair_colour', 'hair_style']

/**
 * The way a forensic artist works: put the witness at ease, then ask about one feature at a time,
 * from the whole face to the details. "I don't remember" is always a good answer. At the end
 * everything is read back to the witness before the sketch is drawn.
 */
export function Interview({ schema, value, onChange, step, onStep, onActive }: Props) {
  const features = schema.features.filter((f) => !(value.hair_length === 'bald' && BALD_HAS_NO.includes(f.key)))
  const last = features.length + 1
  const at = Math.min(step, last)
  const feature = at >= 1 && at <= features.length ? features[at - 1] : null
  const set = (changes: Attributes) => onChange({ ...value, ...changes })

  useEffect(() => {
    onActive?.(feature?.key ?? null)
    return () => onActive?.(null)
  }, [feature?.key]) // eslint-disable-line react-hooks/exhaustive-deps

  if (at === 0) {
    return (
      <div className="space-y-3">
        <h3 className="text-lg">Before the questions</h3>
        <p>Read this to the witness in your own words:</p>
        <blockquote className="border-l-4 border-rule pl-4 text-lead">
          “Take your time. Close your eyes if it helps and think back to the moment you saw the person: where you were, the light, how far away
          they were. I will ask about one part of the face at a time. If you are not sure, just say you don’t remember. Guessing makes the
          sketch worse, not better.”
        </blockquote>
        <Button look="main" onClick={() => onStep(1)}>Start the questions</Button>
      </div>
    )
  }

  if (!feature) {
    const known = features.filter((f) => !isEmpty(value[f.key]))
    return (
      <div className="space-y-3">
        <h3 className="text-lg">Read it back to the witness</h3>
        <p className="text-lead">Ask: “Is this the person you saw? Is anything wrong?” Go back to a question to change it.</p>
        {known.length === 0 ? (
          <p className="text-alert">The witness did not remember anything yet.</p>
        ) : (
          <ul className="divide-y divide-rule">
            {known.map((f) => (
              <li key={f.key} className="flex items-baseline justify-between gap-3 py-1.5" onMouseEnter={() => onActive?.(f.key)} onMouseLeave={() => onActive?.(null)}>
                <span><span className="font-medium">{f.label}:</span> {describe(value, f.key)}</span>
                <button type="button" className="link shrink-0 text-sm" onClick={() => onStep(features.indexOf(f) + 1)}>Change</button>
              </li>
            ))}
          </ul>
        )}
        <Button onClick={() => onStep(features.length)}>Back</Button>
      </div>
    )
  }

  const answered = !isEmpty(value[feature.key])
  return (
    <div className="space-y-4">
      <div>
        <div className="mb-1 flex justify-between text-sm text-lead">
          <span>{feature.section}</span>
          <span>Question {at} of {features.length}</span>
        </div>
        <div className="h-1 bg-rule"><div className="h-1 bg-ink" style={{ width: `${(at / features.length) * 100}%` }} /></div>
      </div>
      <h3 className="text-xl">{feature.question}</h3>
      <FeatureRow feature={feature} schema={schema} value={value} set={set} disabled={false} missing={false} />
      <div className="flex flex-wrap gap-2 border-t border-rule pt-3">
        <Button onClick={() => onStep(at - 1)}>Back</Button>
        <Button look={answered ? 'main' : 'plain'} onClick={() => onStep(at + 1)}>
          {answered ? 'Next' : 'Doesn’t remember'}
        </Button>
        {answered && (
          <Button onClick={() => { set({ [feature.key]: Array.isArray(value[feature.key]) ? [] : null, ...(feature.key === 'age_range' && { age: null }) }); onStep(at + 1) }}>
            Not sure, leave it out
          </Button>
        )}
      </div>
    </div>
  )
}

function describe(value: Attributes, key: string): string {
  const v = value[key]
  if (key === 'age_range' && value.age) return `about ${value.age} years`
  if (Array.isArray(v)) {
    return v
      .map((x) => (typeof x === 'string' ? x : `${(x as { type: string }).type}${(x as { position?: string | null }).position ? ` on ${(x as { position: string }).position}` : ''}`))
      .join(', ')
  }
  return capital(String(v))
}
