import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { JobCard } from '../components/JobCard'
import { SketchImage } from '../components/SketchImage'
import { Button, Marker, Problem } from '../components/ui'
import { rootOf, VersionTree } from '../components/VersionTree'
import { api, download } from '../lib/api'
import { useCase } from '../lib/case'
import { formatTime } from '../lib/format'
import { useAction } from '../lib/hooks'
import { isActive, useJobs } from '../lib/jobs'
import type { Job, Sketch } from '../lib/types'

/** All versions of the case: the variants as they were drawn, or the tree of refinements. */
export function Sketches() {
  const { case: item, sketches, refresh } = useCase()
  const navigate = useNavigate()
  const [view, setView] = useState<'all' | 'tree'>('all')
  const [picked, setPicked] = useState<number[]>([])
  const { jobs, loaded, reload } = useJobs(item.case_id, refresh)

  const roots = sketches.filter((s) => s.parent_id === null)
  const again = useAction(async () => {
    const newest = roots.at(-1)
    if (newest) await api.post<Job>(`/cases/${item.case_id}/generate`, { attribute_id: newest.attribute_id })
    await reload()
  })
  const toggle = (id: number) => setPicked((old) => (old.includes(id) ? old.filter((i) => i !== id) : [...old, id].slice(-6)))

  if (sketches.length === 0 && loaded && jobs.length === 0)
    return (
      <div className="sheet px-6 py-12 text-center">
        <p className="font-medium">No sketches yet</p>
        {item.can_edit && (
          <Link to={item.descriptions > 0 ? '../attributes' : '../describe'} className="button button-main mt-4">
            {item.descriptions > 0 ? 'Check the attributes and draw' : 'Describe the face'}
          </Link>
        )}
      </div>
    )

  return (
    <div className="space-y-6">
      {jobs.map((job) => <JobCard key={job.job_id} job={job} canEdit={item.can_edit} onChanged={() => void reload()} />)}

      {sketches.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div role="group" aria-label="View" className="flex">
            {([['all', 'All versions'], ['tree', 'Version tree']] as const).map(([key, label]) => (
              <button
                key={key}
                type="button"
                aria-pressed={view === key}
                onClick={() => setView(key)}
                className={`border border-ink px-4 py-1.5 font-medium first:border-r-0 ${view === key ? 'bg-ink text-sheet' : 'bg-sheet hover:bg-bench-light'}`}
              >
                {label}
              </button>
            ))}
          </div>
          {item.can_edit && <Button busy={again.busy} disabled={jobs.some((j) => isActive(j) && j.kind === 'generate')} onClick={() => void again.run()}>Draw more variants</Button>}
        </div>
      )}
      <Problem error={again.error} />

      {view === 'tree' ? (
        <VersionTree roots={roots} all={sketches} base="." />
      ) : (
        batches(sketches).map((batch) => (
          <section key={batch[0]!.sketch_id} aria-label={batchTitle(batch, sketches)}>
            <h2 className="text-base font-medium">
              {batchTitle(batch, sketches)} <span className="font-normal text-lead">{formatTime(batch.at(-1)!.created_at)}</span>
            </h2>
            <ul className="mt-2 grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-4">
              {batch.map((s) => <Card key={s.sketch_id} sketch={s} canEdit={item.can_edit} picked={picked.includes(s.sketch_id)} onPick={() => toggle(s.sketch_id)} />)}
            </ul>
          </section>
        ))
      )}

      {picked.length > 0 && view === 'all' && (
        <div className="sheet sticky bottom-0 z-10 flex flex-wrap items-center gap-4 border-t-4 border-marker px-5 py-3">
          <p>{picked.length === 1 ? '1 version picked. Pick another one to compare.' : `${picked.length} versions picked`}</p>
          <Button look="main" disabled={picked.length < 2} onClick={() => navigate(`../compare?${picked.map((id) => `ids=${id}`).join('&')}`)}>Compare</Button>
          <Button onClick={() => setPicked([])}>Clear</Button>
        </div>
      )}
    </div>
  )
}

/** Variants drawn together stay together, and so do the refinements of one first sketch. Newest first. */
function batches(sketches: Sketch[]): Sketch[][] {
  const groups = new Map<string, Sketch[]>()
  for (const s of sketches) {
    const key = s.parent_id === null ? `job ${s.settings.job_id}` : `root ${rootOf(s, sketches).sketch_id}`
    groups.set(key, [...(groups.get(key) ?? []), s])
  }
  return [...groups.values()].sort((a, b) => b.at(-1)!.version_no - a.at(-1)!.version_no)
}

function batchTitle(batch: Sketch[], all: Sketch[]): string {
  const first = batch[0]!
  if (first.parent_id !== null) return `Refined from version ${rootOf(first, all).version_no}`
  return batch.length === 1 ? 'Drawn from the description' : `${batch.length} variants drawn from the description`
}

function Card({ sketch, canEdit, picked, onPick }: { sketch: Sketch; canEdit: boolean; picked: boolean; onPick: () => void }) {
  const save = useAction(() => download(`/sketches/${sketch.sketch_id}/export`))
  return (
    <li className={`flex flex-col border bg-sheet ${picked ? 'border-ink ring-1 ring-ink' : 'border-rule'}`}>
      <Link to={`${sketch.sketch_id}`} className="relative block">
        <SketchImage sketchId={sketch.sketch_id} version={sketch.version_no} />
        <span className="absolute left-0 top-0"><Marker number={sketch.version_no} /></span>
        {sketch.is_final && <span className="absolute right-0 top-0 bg-ink px-2 py-1 text-sm font-semibold text-sheet">Final</span>}
      </Link>
      <div className="flex grow flex-col gap-2 border-t border-rule p-3 text-sm">
        {sketch.refinement && <p className="grow">{sketch.refinement.change}</p>}
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
          <Link to={`${sketch.sketch_id}`} className="link font-semibold">{canEdit ? 'Refine' : 'Open'}<span className="sr-only"> version {sketch.version_no}</span></Link>
          <button type="button" className="link" disabled={save.busy} onClick={() => void save.run()}>Download<span className="sr-only"> version {sketch.version_no}</span></button>
          <label className="flex cursor-pointer items-center gap-1.5">
            <input type="checkbox" className="h-4 w-4 accent-ink" checked={picked} onChange={onPick} />
            Compare<span className="sr-only"> version {sketch.version_no}</span>
          </label>
        </div>
        <Problem error={save.error} />
      </div>
    </li>
  )
}
