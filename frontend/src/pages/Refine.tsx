import { useRef, useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import { areaFromMask, BrushArea, type AreaStep, type BrushHandle } from '../components/BrushArea'
import { JobCard } from '../components/JobCard'
import { MarkFinal } from '../components/MarkFinal'
import { SketchImage } from '../components/SketchImage'
import { Button, Field, HiddenChoice, Marker, Problem } from '../components/ui'
import { rootOf, VersionTree } from '../components/VersionTree'
import { api, ApiError, download } from '../lib/api'
import { useCase } from '../lib/case'
import { capital, describeFields, formatTime, METHOD } from '../lib/format'
import { useAction } from '../lib/hooks'
import { isActive, useJobs } from '../lib/jobs'
import type { Job, Sketch } from '../lib/types'

export function Refine() {
  const { sketchId } = useParams()
  const { sketches } = useCase()
  const sketch = sketches.find((s) => s.sketch_id === Number(sketchId))
  if (!sketch)
    return (
      <p>
        This version does not belong to the case. <Link to="../sketches" className="link">Show all versions</Link>
      </p>
    )
  return <Editor key={sketch.sketch_id} sketch={sketch} />
}

/** Change one feature, or redraw a marked area, and see the new version next to the old one. */
function Editor({ sketch }: { sketch: Sketch }) {
  const { case: item, schema, sketches, refresh } = useCase()
  const { jobs, reload } = useJobs(item.case_id, refresh)
  const [way, setWay] = useState<'feature' | 'area'>('feature')
  const [feature, setFeature] = useState(schema.refine_features[0]!.key)
  const [instruction, setInstruction] = useState('')
  const [steps, setSteps] = useState<AreaStep[]>([])
  const [brush, setBrush] = useState(56)
  const [erase, setErase] = useState(false)
  const [requested, setRequested] = useState<number | null>(null)
  const area = useRef<BrushHandle>(null)

  const chosen = schema.refine_features.find((f) => f.key === feature)!
  const job = jobs.find((j) => j.parent_sketch_id === sketch.sketch_id)
  // The version that was asked for here, as soon as it is finished
  const result = requested === null ? undefined : sketches.find((s) => s.settings.job_id === requested)
  const painting = way === 'area' && !job && !result && item.can_edit

  const draw = useAction(async () => {
    const mask = way === 'area' ? area.current?.mask() : undefined
    if (way === 'area' && !mask) throw new ApiError(0, 'Paint over the part that should be redrawn first.')
    const started = mask
      ? await api.post<Job>(`/sketches/${sketch.sketch_id}/region`, { feature, instruction, mask })
      : await api.post<Job>(`/sketches/${sketch.sketch_id}/refine`, { feature, instruction })
    setRequested(started.job_id)
    await reload()
  })
  const usual = useAction(async () => {
    const blob = await api.blob(`/sketches/${sketch.sketch_id}/area?feature=${feature}`)
    setSteps([...steps, await areaFromMask(blob)])
  })
  const save = useAction(() => download(`/sketches/${sketch.sketch_id}/export`))
  const again = () => {
    setRequested(null)
    setInstruction('')
    setSteps([])
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-4">
          <Marker number={sketch.version_no} size="large" />
          <div>
            <h2>{sketch.refinement?.change ?? `Version ${sketch.version_no}`}</h2>
            <p className="text-sm text-lead">
              {METHOD[sketch.method]}, {formatTime(sketch.created_at)}
              {sketch.refinement && <>, from <Link to={`../sketches/${sketch.refinement.from_sketch_id}`} className="link">version {sketch.refinement.from_version}</Link></>}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {item.can_edit && <MarkFinal key={String(sketch.is_final)} sketch={sketch} onDone={refresh} />}
          <Button busy={save.busy} onClick={() => void save.run()}>Download image</Button>
        </div>
      </div>
      <Problem error={save.error} />

      <div className={`grid gap-x-6 gap-y-8 ${item.can_edit ? 'lg:grid-cols-[minmax(0,1fr)_23rem] lg:grid-rows-[auto_1fr]' : ''}`}>
        <div className={`grid items-start gap-4 ${job || result ? 'sm:grid-cols-2' : 'mx-auto w-full max-w-[34rem]'}`}>
          <Frame label={job || result ? 'Before' : null} sketch={sketch}>
            {painting && (
              <div role="toolbar" aria-label="Brush" className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-rule p-3">
                <div className="flex flex-wrap gap-2">
                  <Button small busy={usual.busy} onClick={() => void usual.run()}>Mark the {chosen.label.toLowerCase()} for me</Button>
                  <Button small aria-pressed={erase} look={erase ? 'main' : 'plain'} onClick={() => setErase(!erase)}>Eraser</Button>
                  <Button small disabled={steps.length === 0} onClick={() => setSteps(steps.slice(0, -1))}>Undo</Button>
                  <Button small disabled={steps.length === 0} onClick={() => setSteps([])}>Clear</Button>
                </div>
                <label className="flex grow items-center gap-3 text-sm">
                  Brush size
                  <input type="range" min={12} max={160} step={4} value={brush} onChange={(e) => setBrush(Number(e.target.value))} className="min-w-[6rem] grow accent-ink" />
                </label>
                <p className="w-full text-sm text-lead">Paint over the part to redraw. Everything else stays exactly as it is.</p>
                {usual.error && <div className="w-full"><Problem error={usual.error} /></div>}
              </div>
            )}
            {painting ? (
              <BrushArea ref={area} size={sketch.settings.size} steps={steps} onSteps={setSteps} brush={brush} erase={erase}>
                <SketchImage sketchId={sketch.sketch_id} version={sketch.version_no} />
              </BrushArea>
            ) : (
              <SketchImage sketchId={sketch.sketch_id} version={sketch.version_no} />
            )}
          </Frame>
          {job && !result && <JobCard job={job} canEdit={item.can_edit} onChanged={() => void reload()} />}
          {result && (
            <Frame label="After" sketch={result}>
              <SketchImage sketchId={result.sketch_id} version={result.version_no} />
              <div className="space-y-3 border-t border-rule p-4">
                <p>{result.refinement?.change}</p>
                <div className="flex flex-wrap gap-2">
                  <Link to={`../sketches/${result.sketch_id}`} className="button button-main button-small">Continue with version {result.version_no}</Link>
                  <Button small onClick={again}>Change version {sketch.version_no} again</Button>
                </div>
              </div>
            </Frame>
          )}
        </div>


        {item.can_edit && (
          <form className="sheet h-fit space-y-5 p-5 lg:col-start-2 lg:row-span-2 lg:row-start-1" onSubmit={(e) => { e.preventDefault(); void draw.run() }}>
            <div role="group" aria-label="What to redraw" className="grid grid-cols-2">
              {([['feature', 'One feature'], ['area', 'A marked area']] as const).map(([key, label]) => (
                <button key={key} type="button" aria-pressed={way === key} onClick={() => setWay(key)} className={`border border-ink px-2 py-2 font-medium first:border-r-0 ${way === key ? 'bg-ink text-sheet' : 'hover:bg-bench-light'}`}>
                  {label}
                </button>
              ))}
            </div>

            <fieldset>
              <legend className="mb-1 font-medium">{way === 'area' ? 'What is in the area?' : 'Which feature is wrong?'}</legend>
              <div className="max-h-[17rem] divide-y divide-rule overflow-y-auto border border-rule lg:max-h-none">
                {schema.refine_features.map((f) => (
                  <label key={f.key} className={`relative flex cursor-pointer items-baseline gap-3 px-3 py-1 ${feature === f.key ? 'bg-ink text-sheet' : 'hover:bg-bench-light'}`}>
                    <HiddenChoice type="radio" name="feature" checked={feature === f.key} onChange={() => setFeature(f.key)} />
                    <span className="w-28 shrink-0 font-medium">{f.label}</span>
                    <span className={`min-w-0 text-sm ${feature === f.key ? 'text-bench' : 'text-lead'}`}>{capital(describeFields(sketch.attributes, f.fields))}</span>
                  </label>
                ))}
              </div>
            </fieldset>

            <Field
              label={way === 'area' ? 'What should change? (optional)' : 'What should change?'}
              hint={way === 'area' ? 'Leave it empty to draw the area again with the same description.' : `For example: ${chosen.example}`}
            >
              {(p) => <input {...p} className="field" maxLength={300} required={way === 'feature'} value={instruction} onChange={(e) => setInstruction(e.target.value)} placeholder={way === 'area' ? chosen.example : undefined} />}
            </Field>
            {chosen.values.length > 0 && (
              <div className="!mt-2 flex flex-wrap gap-1.5" role="group" aria-label={`Values for ${chosen.label}`}>
                {chosen.values.map((v) => (
                  <button key={v} type="button" onClick={() => setInstruction(v)} className="rounded border border-rule px-2 py-0.5 text-sm hover:border-ink">{capital(v)}</button>
                ))}
              </div>
            )}

            <Problem error={draw.error} />
            <Button type="submit" look="main" className="w-full" busy={draw.busy || (job && isActive(job))} disabled={Boolean(result)}>
              {job && isActive(job) ? 'Drawing the new version' : 'Draw new version'}
            </Button>
          </form>
        )}

        <section>
          <h2 className="mb-3">Version tree</h2>
          <VersionTree roots={[rootOf(sketch, sketches)]} all={sketches} current={sketch.sketch_id} base="../sketches" />
        </section>
      </div>

      <HowDrawn sketch={sketch} />
    </div>
  )
}

function Frame({ label, sketch, children }: { label: string | null; sketch: Sketch; children: ReactNode }) {
  return (
    <figure className="sheet">
      {label && (
        <figcaption className="flex items-center gap-2 border-b border-rule px-3 py-2 font-medium">
          <Marker number={sketch.version_no} size="small" /> {label}
        </figcaption>
      )}
      {children}
    </figure>
  )
}

/** The exact settings, so that a sketch can be drawn again (FR-GEN-02). */
function HowDrawn({ sketch }: { sketch: Sketch }) {
  const rows: [string, ReactNode][] = [
    ['Seed', sketch.seed],
    ['Steps', sketch.steps],
    ['Guidance', sketch.guidance],
    ['Size', `${sketch.settings.size} × ${sketch.settings.size}`],
    ['Model', sketch.settings.model],
    ['Front-face guide', sketch.settings.front_face_guide ? 'On' : 'Off'],
    ['Text', sketch.prompt],
    ['Avoid', sketch.negative_prompt],
  ]
  return (
    <details className="border-t border-rule pt-4">
      <summary className="w-fit cursor-pointer font-medium">How version {sketch.version_no} was drawn</summary>
      <dl className="mt-3 grid gap-x-6 gap-y-1.5 text-sm sm:grid-cols-[9rem_1fr]">
        {rows.map(([name, value]) => (
          <div key={name} className="contents">
            <dt className="text-lead">{name}</dt>
            <dd className="mb-1 break-words font-mono text-xs sm:mb-0 sm:pt-0.5">{value}</dd>
          </div>
        ))}
      </dl>
    </details>
  )
}
