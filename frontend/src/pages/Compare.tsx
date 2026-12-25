import { useState, type CSSProperties } from 'react'
import { Link, useSearchParams } from 'react-router'
import { MarkFinal } from '../components/MarkFinal'
import { SketchImage } from '../components/SketchImage'
import { HiddenChoice, Loading, Marker, Problem } from '../components/ui'
import { useCase } from '../lib/case'
import { capital } from '../lib/format'
import { useData } from '../lib/hooks'
import type { Comparison, Sketch } from '../lib/types'

const MOST = 6

/** Versions side by side with their differences pointed out (FR-VER-01). */
export function Compare() {
  const { sketches } = useCase()
  const [params, setParams] = useSearchParams()
  const known = new Set(sketches.map((s) => s.sketch_id))
  const ids = params.getAll('ids').map(Number).filter((id) => known.has(id))
  const toggle = (id: number) => {
    const next = ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id].slice(-MOST)
    setParams(new URLSearchParams(next.map((i) => ['ids', String(i)])), { replace: true })
  }

  if (sketches.length < 2)
    return (
      <div className="sheet px-6 py-12 text-center">
        <p className="font-medium">There is nothing to compare yet</p>
        <p className="mt-1 text-lead">You need at least two versions. <Link to="../sketches" className="link">Go to the sketches</Link></p>
      </div>
    )
  return (
    <div className="space-y-8">
      <fieldset>
        <legend className="mb-2 font-medium">Choose two or more versions</legend>
        <div className="scroll-x flex gap-2 pb-2">
          {sketches.map((s) => (
            <label key={s.sketch_id} className={`relative block w-20 shrink-0 cursor-pointer border-2 ${ids.includes(s.sketch_id) ? 'border-ink' : 'border-transparent opacity-70 hover:opacity-100'}`}>
              <HiddenChoice type="checkbox" checked={ids.includes(s.sketch_id)} onChange={() => toggle(s.sketch_id)} />
              <SketchImage sketchId={s.sketch_id} version={s.version_no} thumb />
              <span className="absolute left-0 top-0"><Marker number={s.version_no} size="small" /></span>
            </label>
          ))}
        </div>
      </fieldset>
      {ids.length >= 2 && <SideBySide ids={ids} />}
    </div>
  )
}

function SideBySide({ ids }: { ids: number[] }) {
  const { case: item, refresh, sketches } = useCase()
  const [onlyDifferent, setOnlyDifferent] = useState(true)
  const result = useData<Comparison>(`/cases/${item.case_id}/compare?${ids.map((id) => `ids=${id}`).join('&')}`)

  if (result.error) return <Problem error={result.error} />
  if (!result.data) return <Loading what="comparison" />
  const { versions, attributes } = result.data
  const different = attributes.filter((a) => a.different)
  const rows = onlyDifferent ? different : attributes
  const isFinal = (s: Sketch) => sketches.find((x) => x.sketch_id === s.sketch_id)?.is_final ?? s.is_final

  return (
    <>
      <section>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h2>
            {different.length === 0 ? 'Same attributes, different drawing' : different.length === 1 ? '1 attribute is different' : `${different.length} attributes are different`}
          </h2>
          {different.length > 0 && (
            <label className="flex cursor-pointer items-center gap-2 text-sm">
              <input type="checkbox" className="h-4 w-4 accent-ink" checked={!onlyDifferent} onChange={(e) => setOnlyDifferent(!e.target.checked)} />
              Show attributes that are the same
            </label>
          )}
        </div>
        <div className="sheet scroll-x">
          <table
            className="table-plain min-w-[calc(5.5rem+var(--versions)*7.5rem)] sm:min-w-[calc(9rem+var(--versions)*11rem)]"
            style={{ '--versions': versions.length } as CSSProperties}
          >
            <thead>
              <tr>
                <th scope="col" className="w-[5.5rem] sm:w-36">Version</th>
                {versions.map((v) => (
                  <th key={v.sketch_id} scope="col">
                    <Link to={`../sketches/${v.sketch_id}`} className="relative block max-w-[20rem] border border-rule hover:border-ink">
                      <SketchImage sketchId={v.sketch_id} version={v.version_no} />
                      <span className="absolute left-0 top-0"><Marker number={v.version_no} /></span>
                      {isFinal(v) && <span className="absolute right-0 top-0 bg-ink px-2 py-1 text-sheet">Final</span>}
                    </Link>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.key} className={row.different ? 'bg-marker-pale' : ''}>
                  <th scope="row" className="!border-b !border-rule !font-medium">
                    {row.label}
                    {row.different && <span className="sr-only"> (different)</span>}
                  </th>
                  {row.values.map((value, i) => (
                    <td key={i} className={row.different && value !== row.values[0] ? 'font-semibold' : ''}>{capital(value)}</td>
                  ))}
                </tr>
              ))}
              <tr>
                <th scope="row" className="!border-b !border-rule !font-medium">Seed</th>
                {versions.map((v) => <td key={v.sketch_id} className="font-mono text-xs">{v.seed}</td>)}
              </tr>
              {item.can_edit && (
                <tr>
                  <td className="!border-0" />
                  {versions.map((v) => {
                    const now = sketches.find((s) => s.sketch_id === v.sketch_id) ?? v
                    return <td key={v.sketch_id} className="!border-0"><MarkFinal key={String(now.is_final)} small sketch={now} onDone={refresh} /></td>
                  })}
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
      {versions.length === 2 && <Overlay a={versions[0]!} b={versions[1]!} />}
    </>
  )
}

/** Two versions on top of each other with a movable edge: even small changes become visible. */
function Overlay({ a, b }: { a: Sketch; b: Sketch }) {
  const [edge, setEdge] = useState(50)
  return (
    <section className="grid items-center gap-6 md:grid-cols-[minmax(0,26rem)_1fr]">
      <div className="sheet relative">
        <SketchImage sketchId={a.sketch_id} version={a.version_no} />
        <div className="absolute inset-0" style={{ clipPath: `inset(0 0 0 ${edge}%)` }}>
          <SketchImage sketchId={b.sketch_id} version={b.version_no} />
        </div>
        <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-ink ring-1 ring-marker" style={{ left: `${edge}%` }} />
        <span className="absolute left-0 top-0"><Marker number={a.version_no} /></span>
        <span className="absolute right-0 top-0"><Marker number={b.version_no} /></span>
        <input type="range" min={0} max={100} value={edge} onChange={(e) => setEdge(Number(e.target.value))} aria-label={`Edge between version ${a.version_no} and version ${b.version_no}`} className="absolute inset-0 h-full w-full cursor-ew-resize opacity-0" />
      </div>
      <div>
        <h2>On top of each other</h2>
        <p className="mt-1 max-w-prose text-lead">Drag across the picture to move between version {a.version_no} and version {b.version_no}.</p>
        <input type="range" min={0} max={100} value={edge} onChange={(e) => setEdge(Number(e.target.value))} aria-hidden="true" tabIndex={-1} className="mt-4 w-full max-w-sm accent-ink" />
      </div>
    </section>
  )
}
