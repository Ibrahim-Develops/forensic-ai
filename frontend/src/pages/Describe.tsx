import { useEffect, useRef, useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { AttributeEditor, emptyAttributes } from '../components/AttributeEditor'
import { Interview } from '../components/Interview'
import { FaceMap } from '../components/FaceMap'
import { Questions, UnclearList } from '../components/Questions'
import { Button, Problem } from '../components/ui'
import { WitnessField } from '../components/WitnessText'
import { api } from '../lib/api'
import { useCase } from '../lib/case'
import { isEmpty } from '../lib/format'
import { messageOf, useAction, useDebounced } from '../lib/hooks'
import type { Attributes, AttributeSet, CheckedText, OutlineLine } from '../lib/types'

type Way = 'free_text' | 'form' | 'interview'
interface Draft {
  way: Way
  text: string
  attributes: Attributes
  step: number
}

/** What the witness remembers: in their own words (FR-DESC-01), feature by feature (FR-DESC-02), or in an interview like a forensic artist's. */
export function Describe() {
  const { case: item, schema, refresh } = useCase()
  const navigate = useNavigate()
  const store = `forensic-ai-draft-${item.case_id}`
  const [draft, setDraft] = useState<Draft>(() => {
    const fresh: Draft = { way: 'free_text', text: '', attributes: emptyAttributes(schema), step: 0 }
    try {
      return { ...fresh, ...(JSON.parse(sessionStorage.getItem(store) ?? '{}') as Partial<Draft>) }
    } catch {
      return fresh
    }
  })
  const [active, setActive] = useState<string | null>(null)
  const field = useRef<HTMLTextAreaElement>(null)
  useEffect(() => sessionStorage.setItem(store, JSON.stringify(draft)), [store, draft])

  const isText = draft.way === 'free_text'
  const reading = useReading(draft)

  const save = useAction(async () => {
    const body = isText ? { source: 'free_text', text: draft.text } : { source: 'form', attributes: draft.attributes }
    const saved = await api.post<AttributeSet>(`/cases/${item.case_id}/descriptions`, body)
    sessionStorage.removeItem(store)
    refresh()
    navigate(`../attributes/${saved.attribute_id}`)
  })

  /** Start a line such as "Nose: " so that the answer can be typed straight away. */
  const answer = (key: string) => {
    const label = key === 'marks' ? 'Scars or marks' : schema.features.find((f) => f.key === key)?.label
    const text = `${draft.text.trimEnd()}${draft.text.trim() ? '\n' : ''}${label}: `
    setDraft({ ...draft, text })
    requestAnimationFrame(() => {
      field.current?.focus()
      field.current?.setSelectionRange(text.length, text.length)
    })
  }

  if (!item.can_edit) return <Navigate to=".." replace />
  const nothing = isText ? draft.text.trim() === '' : Object.values(draft.attributes).every(isEmpty)
  const gaps = reading.missing.filter((key) => schema.features.find((f) => f.key === key)?.core).length

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
      <div className="min-w-0">
        <div role="tablist" aria-label="Kind of description" className="flex gap-1">
          {([['free_text', 'In the witness’s words'], ['interview', 'Interview'], ['form', 'Guided form']] as const).map(([way, label]) => (
            <button
              key={way}
              type="button"
              role="tab"
              id={`tab-${way}`}
              aria-controls="description"
              aria-selected={draft.way === way}
              tabIndex={draft.way === way ? 0 : -1}
              onClick={() => setDraft({ ...draft, way })}
              onKeyDown={(e) => {
                if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
                const ways: Way[] = ['free_text', 'interview', 'form']
                const other = ways[(ways.indexOf(way) + (e.key === 'ArrowRight' ? 1 : 2)) % 3]!
                setDraft({ ...draft, way: other })
                document.getElementById(`tab-${other}`)?.focus()
              }}
              className={`px-4 py-2.5 font-medium ${draft.way === way ? 'bg-sheet' : 'text-lead hover:text-ink'}`}
            >
              {label}
            </button>
          ))}
        </div>

        <div id="description" role="tabpanel" aria-labelledby={`tab-${draft.way}`} className="sheet space-y-4 p-5">
          {isText ? (
            <>
              <label htmlFor="witness-text" className="block font-medium">What did the person look like?</label>
              <WitnessField
                id="witness-text"
                value={draft.text}
                onChange={(text) => setDraft({ ...draft, text })}
                evidence={reading.evidence}
                active={active}
                inputRef={field}
                aria-describedby="witness-hint"
              />
              <p id="witness-hint" className="text-sm text-lead">
                <span className="bg-marker-pale px-1 shadow-[inset_0_-2px_0_#f6c700]">Marked words</span> are understood and will be
                drawn. Left and right mean the person’s own left and right.
              </p>
              <UnclearList items={reading.unclear} />
              {reading.unused.length > 0 && (
                <p className="text-lead">Kept in the case but not drawn: {reading.unused.join(', ')}</p>
              )}
            </>
          ) : draft.way === 'interview' ? (
            <Interview
              schema={schema}
              value={draft.attributes}
              onChange={(attributes) => setDraft((d) => ({ ...d, attributes }))}
              step={draft.step}
              onStep={(step) => setDraft((d) => ({ ...d, step }))}
              onActive={setActive}
            />
          ) : (
            <AttributeEditor schema={schema} value={draft.attributes} onChange={(attributes) => setDraft({ ...draft, attributes })} onActive={setActive} />
          )}
          <Problem error={save.error ?? reading.error} />
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-rule pt-4">
            <Button look="main" busy={save.busy} disabled={nothing} onClick={() => void save.run()}>Save and check attributes</Button>
            {!nothing && gaps > 0 && (
              <p className="text-sm text-lead">
                {gaps === 1 ? '1 important detail is' : `${gaps} important details are`} still missing. You can continue without {gaps === 1 ? 'it' : 'them'}.
              </p>
            )}
          </div>
        </div>
      </div>

      <aside className="space-y-4 lg:sticky lg:top-4 lg:self-start">
        <div className="sheet p-3">
          <FaceMap lines={reading.outline} missing={reading.missing} active={active} className="mx-auto w-full max-w-[19rem]" />
          <p className="pb-1 text-center text-sm text-lead">Dashed parts are not described yet</p>
        </div>
        <section>
          <h2 className="mb-1">Ask the witness</h2>
          <Questions schema={schema} missing={reading.missing} onActive={setActive} onAnswer={isText ? answer : undefined} />
        </section>
      </aside>
    </div>
  )
}

const NOTHING: CheckedText = { attributes: {}, missing: [], unclear: [], unused: [], evidence: [], outline: [] }

/** Reads the draft a moment after each change. Nothing is saved by this. */
function useReading(draft: Draft): CheckedText & { error: string | null } {
  const late = useDebounced(draft, 250)
  const [state, setState] = useState<{ of: Draft; result: CheckedText } | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const stop = new AbortController()
    const request =
      late.way === 'free_text'
        ? api.post<CheckedText>('/descriptions/check', { text: late.text }, stop.signal)
        : api
            .post<{ missing: string[]; outline: OutlineLine[] }>('/outline', { attributes: late.attributes }, stop.signal)
            .then((r) => ({ ...NOTHING, ...r }))
    request.then(
      (result) => {
        setState({ of: late, result })
        setError(null)
      },
      (problem: unknown) => !stop.signal.aborted && setError(messageOf(problem)),
    )
    return () => stop.abort()
  }, [late])

  const result = state?.result ?? NOTHING
  // Positions in the text stay right only as long as the user types at the end
  const evidence = state && draft.text.startsWith(state.of.text) && draft.way === 'free_text' ? result.evidence : []
  return { ...result, evidence, error }
}
