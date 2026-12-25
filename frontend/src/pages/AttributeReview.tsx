import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { AttributeEditor } from '../components/AttributeEditor'
import { FaceMap } from '../components/FaceMap'
import { Questions, UnclearList } from '../components/Questions'
import { Button, Loading, Notice, Problem } from '../components/ui'
import { MarkedText } from '../components/WitnessText'
import { api } from '../lib/api'
import { useCase } from '../lib/case'
import { formatTime } from '../lib/format'
import { useAction, useData, useDebounced } from '../lib/hooks'
import type { Attributes, AttributeSet, Job, OutlineLine, TimelineEvent } from '../lib/types'

/** What the system understood, to be corrected before anything is drawn (FR-NLP-03). */
export function AttributeReview() {
  const { case: item } = useCase()
  const { attributeId } = useParams()
  const navigate = useNavigate()
  const timeline = useData<TimelineEvent[]>(`/cases/${item.case_id}/timeline`)
  const descriptions = (timeline.data ?? []).filter((e) => e.attribute_id)
  const chosen = attributeId ?? descriptions.at(-1)?.attribute_id
  const set = useData<AttributeSet>(chosen ? `/attribute-sets/${chosen}` : null)

  // Sketches keep the attributes they were drawn with, so a correction after that has a new number
  const showSaved = (saved: AttributeSet) => {
    set.setData(saved, `/attribute-sets/${saved.attribute_id}`)
    if (saved.attribute_id !== set.data?.attribute_id) {
      timeline.reload()
      navigate(`../attributes/${saved.attribute_id}`, { replace: true })
    }
  }

  const error = timeline.error ?? set.error
  if (error) return <Problem error={error} />
  if (!timeline.data || (chosen && !set.data)) return <Loading what="attributes" />
  if (!set.data)
    return (
      <div className="sheet px-6 py-12 text-center">
        <p className="font-medium">Nothing is described yet</p>
        {item.can_edit && <Link to="../describe" className="button button-main mt-4">Describe the face</Link>}
      </div>
    )
  return (
    <>
      {descriptions.length > 1 && (
        <label className="mb-4 flex flex-wrap items-center gap-2">
          Description
          <select
            className="field !w-auto"
            value={descriptions.some((d) => d.attribute_id === set.data!.attribute_id) ? set.data.attribute_id : ''}
            onChange={(e) => navigate(`../attributes/${e.target.value}`)}
          >
            {!descriptions.some((d) => d.attribute_id === set.data!.attribute_id) && <option value="">Of a refined sketch</option>}
            {descriptions.map((d) => <option key={d.attribute_id} value={d.attribute_id!}>{formatTime(d.time)}</option>)}
          </select>
        </label>
      )}
      <Review set={set.data} onSaved={showSaved} />
    </>
  )
}

function Review({ set, onSaved }: { set: AttributeSet; onSaved: (saved: AttributeSet) => void }) {
  const { case: item, schema, refresh } = useCase()
  const navigate = useNavigate()
  const [attributes, setAttributes] = useState<Attributes>(set.attributes)
  const [active, setActive] = useState<string | null>(null)
  const [view, setView] = useState<{ missing: string[]; outline: OutlineLine[] }>({ missing: set.missing_fields, outline: [] })
  const late = useDebounced(attributes, 150)
  const changed = JSON.stringify(attributes) !== JSON.stringify(set.attributes)

  const [shown, setShown] = useState(set.attribute_id)
  if (shown !== set.attribute_id) {
    setShown(set.attribute_id)
    setAttributes(set.attributes)
  }

  useEffect(() => {
    const stop = new AbortController()
    api.post<{ missing: string[]; outline: OutlineLine[] }>('/outline', { attributes: late }, stop.signal).then(setView, () => {})
    return () => stop.abort()
  }, [late])

  const approve = async () => {
    const saved = await api.put<AttributeSet>(`/attribute-sets/${set.attribute_id}`, { attributes })
    setAttributes(saved.attributes)
    onSaved(saved)
    return saved
  }
  const save = useAction(async () => {
    await approve()
    refresh()
  })
  const generate = useAction(async () => {
    const saved = await approve()
    await api.post<Job>(`/cases/${item.case_id}/generate`, { attribute_id: saved.attribute_id })
    refresh()
    navigate('../sketches')
  })

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
      <div className="min-w-0 space-y-4">
        <div className="sheet p-5">
          <AttributeEditor schema={schema} value={attributes} onChange={setAttributes} onActive={setActive} missing={view.missing} disabled={!item.can_edit} />
        </div>
        {item.can_edit && (
          <div className="sheet sticky bottom-0 z-10 space-y-3 px-5 py-4">
            <Problem error={generate.error ?? save.error} />
            <div className="flex flex-wrap items-center gap-3">
              <Button look="main" busy={generate.busy} disabled={save.busy} onClick={() => void generate.run()}>Draw sketches</Button>
              <Button busy={save.busy} disabled={!changed || generate.busy} onClick={() => void save.run()}>Save only</Button>
              {changed && <span className="text-sm text-lead">Your corrections are not saved yet</span>}
            </div>
          </div>
        )}
      </div>

      <aside className="space-y-5 lg:sticky lg:top-4 lg:self-start">
        <div className="sheet p-3">
          <FaceMap lines={view.outline} missing={view.missing} active={active} className="mx-auto w-full max-w-[19rem]" />
        </div>
        <section>
          <h2 className="mb-1">{set.description.source === 'form' ? 'From the guided form' : 'In the witness’s words'}</h2>
          <p className="whitespace-pre-line break-words">
            <MarkedText text={set.description.text} evidence={set.evidence} active={active} schema={schema} />
          </p>
        </section>
        {(set.unclear.length > 0 || set.unused.length > 0) && set.origin === 'extracted' && (
          <section className="space-y-2">
            <h2>Unclear</h2>
            <UnclearList items={set.unclear} />
            {set.unused.length > 0 && <Notice kind="plain">Not drawn: {set.unused.join(', ')}</Notice>}
          </section>
        )}
        {view.missing.length > 0 && (
          <section>
            <h2 className="mb-1">Ask the witness</h2>
            <Questions schema={schema} missing={view.missing} onActive={setActive} />
            <p className="mt-2 text-sm text-lead">What stays open is drawn plainly. A man, for example, gets no beard.</p>
          </section>
        )}
        <details>
          <summary className="cursor-pointer font-medium">Text sent to the image model</summary>
          {changed && <p className="mt-2 text-sm text-lead">As last saved, without your newest corrections.</p>}
          <p className="mt-2 break-words font-mono text-xs">{set.prompt}</p>
          <p className="mt-2 break-words font-mono text-xs text-lead">Avoid: {set.negative_prompt}</p>
        </details>
      </aside>
    </div>
  )
}
