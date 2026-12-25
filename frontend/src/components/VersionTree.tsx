import { Link } from 'react-router'
import type { Sketch } from '../lib/types'
import { SketchImage } from './SketchImage'
import { Marker } from './ui'

/** The first sketch that a version goes back to. */
export function rootOf(sketch: Sketch, all: Sketch[]): Sketch {
  const parent = sketch.parent_id && all.find((s) => s.sketch_id === sketch.parent_id)
  return parent ? rootOf(parent, all) : sketch
}

/** How versions came from each other (FR-REF-03). Every version can be opened and refined again. */
export function VersionTree({ roots, all, current, base }: { roots: Sketch[]; all: Sketch[]; current?: number; base: string }) {
  return (
    <ul className="space-y-4">
      {roots.map((root) => <li key={root.sketch_id}><Branch sketch={root} all={all} current={current} base={base} /></li>)}
    </ul>
  )
}

function Branch({ sketch, all, current, base }: { sketch: Sketch; all: Sketch[]; current?: number; base: string }) {
  const children = all.filter((s) => s.parent_id === sketch.sketch_id)
  const isCurrent = sketch.sketch_id === current
  return (
    <>
      <Link
        to={`${base}/${sketch.sketch_id}`}
        aria-current={isCurrent ? 'page' : undefined}
        className={`flex w-fit max-w-full items-center gap-3 border bg-sheet pr-4 hover:border-ink ${isCurrent ? 'border-ink ring-1 ring-ink' : 'border-rule'}`}
      >
        <span className="h-[4.4rem] w-16 shrink-0 overflow-hidden"><SketchImage sketchId={sketch.sketch_id} version={sketch.version_no} thumb /></span>
        <Marker number={sketch.version_no} />
        <span className="min-w-0 py-1 text-sm">
          <span className="block">{sketch.refinement?.change ?? 'Drawn from the description'}</span>
          {sketch.is_final && <span className="block font-semibold">Final sketch</span>}
        </span>
      </Link>
      {children.length > 0 && (
        <ul className="ml-8 space-y-3 border-l-2 border-rule pt-3">
          {children.map((child) => (
            <li key={child.sketch_id} className="relative pl-6 before:absolute before:left-0 before:top-9 before:w-6 before:border-t-2 before:border-rule">
              <Branch sketch={child} all={all} current={current} base={base} />
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
