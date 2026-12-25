import { useId } from 'react'
import { capital, isEmpty } from '../lib/format'
import type { AttributeValue, Attributes, Feature, Mark, Schema } from '../lib/types'
import { Button } from './ui'

interface Props {
  schema: Schema
  value: Attributes
  onChange: (next: Attributes) => void
  /** Reports the feature that the user is working on, to point it out in the face map. */
  onActive?: (feature: string | null) => void
  disabled?: boolean
  /** Features without a value that should stand out (FR-DESC-03). */
  missing?: string[]
}

const rangeOf = (age: number) => (age < 20 ? 'under 20' : age < 30 ? '20-30' : age < 40 ? '30-40' : age < 50 ? '40-50' : '50+')
const BALD_HAS_NO = ['hair_type', 'hair_colour', 'hair_style']

/** All facial features with their allowed values. Used for the guided form and for the review. */
export function AttributeEditor({ schema, value, onChange, onActive, disabled = false, missing = [] }: Props) {
  const sections = [...new Set(schema.features.map((f) => f.section))]
  const set = (changes: Attributes) => onChange({ ...value, ...changes })

  return (
    <div className="divide-y divide-rule">
      {sections.map((section) => (
        <section key={section} className="py-4 first:pt-0 last:pb-0">
          <h3 className="mb-2 text-lg">{section}</h3>
          <div className="space-y-3">
            {schema.features
              .filter((f) => f.section === section)
              .map((feature) => (
                <div key={feature.key} onFocus={() => onActive?.(feature.key)} onBlur={() => onActive?.(null)} onMouseEnter={() => onActive?.(feature.key)} onMouseLeave={() => onActive?.(null)}>
                  <FeatureRow feature={feature} schema={schema} value={value} set={set} disabled={disabled} missing={missing.includes(feature.key)} />
                </div>
              ))}
          </div>
        </section>
      ))}
    </div>
  )
}

interface RowProps {
  feature: Feature
  schema: Schema
  value: Attributes
  set: (changes: Attributes) => void
  disabled: boolean
  missing: boolean
}

export function FeatureRow({ feature, schema, value, set, disabled, missing }: RowProps) {
  const current = value[feature.key]
  const name = useId()
  const notUsed = value.hair_length === 'bald' && BALD_HAS_NO.includes(feature.key)

  const choose = (groupValues: string[], picked: string) => {
    if (feature.kind === 'single') {
      const next = current === picked ? null : picked
      return set({ [feature.key]: next, ...(feature.key === 'age_range' && { age: null }) })
    }
    // Only one value of a group can be true: lips are thin or full, not both
    const others = (current as string[]).filter((v) => !groupValues.includes(v))
    const had = (current as string[]).includes(picked)
    set({ [feature.key]: had ? others : [...others, picked] })
  }

  return (
    <div role="group" aria-labelledby={name} className="grid gap-x-4 gap-y-1 sm:grid-cols-[9.5rem_1fr]">
      <p id={name} className="flex items-baseline gap-2 font-medium sm:pt-1">
        {feature.label}
        {missing && feature.core && <span className="text-sm font-normal text-alert">missing</span>}
      </p>
      {notUsed ? (
        <p className="py-1 text-lead">Not used for a bald head</p>
      ) : feature.kind === 'marks' ? (
        <Marks value={(current as Mark[]) ?? []} schema={schema} disabled={disabled} onChange={(marks) => set({ marks })} />
      ) : (
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          {feature.groups.map((group) => (
            <div key={group.label} role="group" aria-label={`${feature.label}, ${group.label}`} className="flex flex-wrap gap-1.5">
              {group.values.map((v) => (
                <Choice key={v} label={v} chosen={isChosen(current, v)} disabled={disabled} onClick={() => choose(group.values, v)} />
              ))}
            </div>
          ))}
          {feature.key === 'age_range' && (
            <label className="flex items-center gap-2 text-sm">
              or about
              <input
                type="number"
                inputMode="numeric"
                min={schema.age.min}
                max={schema.age.max}
                disabled={disabled}
                className="field field-small !w-20"
                value={value.age === null || value.age === undefined ? '' : String(value.age)}
                onChange={(e) => {
                  const age = e.target.value === '' ? null : Math.round(Number(e.target.value))
                  const known = age !== null && age >= schema.age.min && age <= schema.age.max
                  set(known ? { age, age_range: rangeOf(age) } : { age })
                }}
              />
              years
            </label>
          )}
        </div>
      )}
    </div>
  )
}

const isChosen = (current: AttributeValue | undefined, v: string) =>
  Array.isArray(current) ? (current as string[]).includes(v) : current === v

function Choice({ label, chosen, disabled, onClick }: { label: string; chosen: boolean; disabled: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={chosen}
      disabled={disabled}
      onClick={onClick}
      className={`min-h-[2rem] rounded border px-3 py-0.5 text-sm transition-colors ${
        chosen
          ? 'border-ink bg-ink font-medium text-sheet'
          : `border-rule bg-sheet ${disabled ? 'text-lead opacity-60' : 'hover:border-ink'}`
      }`}
    >
      {capital(label)}
    </button>
  )
}

function Marks({ value, schema, disabled, onChange }: { value: Mark[]; schema: Schema; disabled: boolean; onChange: (marks: Mark[]) => void }) {
  const change = (i: number, part: Partial<Mark>) => onChange(value.map((m, k) => (k === i ? { ...m, ...part } : m)))
  const needsPlace = (m: Mark) => !m.position && m.type !== 'freckles'
  return (
    <div className="space-y-2">
      {value.map((mark, i) => (
        <div key={i} className="flex flex-wrap items-center gap-2">
          <select aria-label={`Mark ${i + 1}, kind`} className="field field-small" disabled={disabled} value={mark.type} onChange={(e) => change(i, { type: e.target.value })}>
            {schema.mark_types.map((t) => <option key={t} value={t}>{capital(t)}</option>)}
          </select>
          <select
            aria-label={`Mark ${i + 1}, place. Left and right are the person's own`}
            className={`field field-small ${needsPlace(mark) ? '!border-alert' : ''}`}
            disabled={disabled}
            value={mark.position ?? ''}
            onChange={(e) => change(i, { position: e.target.value || null })}
          >
            <option value="">Where?</option>
            {schema.mark_positions.map((p) => <option key={p} value={p}>{capital(p)}</option>)}
          </select>
          {!disabled && (
            <Button small onClick={() => onChange(value.filter((_, k) => k !== i))}>
              Remove<span className="sr-only"> {mark.type}</span>
            </Button>
          )}
        </div>
      ))}
      {!disabled && value.length < 6 && (
        <div className="flex flex-wrap items-center gap-3">
          <Button small onClick={() => onChange([...value, { type: schema.mark_types[0] ?? 'scar', position: null }])}>Add a mark</Button>
          {!isEmpty(value) && <span className="text-sm text-lead">Left and right are the person’s own.</span>}
        </div>
      )}
      {value.some(needsPlace) && <p className="text-sm text-alert">A mark without a place is not drawn.</p>}
      {disabled && isEmpty(value) && <p className="py-1 text-lead">None</p>}
    </div>
  )
}

/** The editor's starting point: every feature present, nothing described. */
export function emptyAttributes(schema: Schema): Attributes {
  const out: Attributes = { age: null }
  for (const f of schema.features) out[f.key] = f.kind === 'single' ? null : []
  return out
}
