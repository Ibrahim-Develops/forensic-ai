import { Link } from 'react-router'
import { SketchImage } from '../components/SketchImage'
import { Loading, Marker, Problem } from '../components/ui'
import { useCase } from '../lib/case'
import { formatTime } from '../lib/format'
import { useData } from '../lib/hooks'
import type { TimelineEvent } from '../lib/types'

/** Everything that happened in the case, in time order (FR-CASE-03). */
export function CaseHistory() {
  const { case: item, sketches } = useCase()
  const timeline = useData<TimelineEvent[]>(`/cases/${item.case_id}/timeline`)
  const numbers = new Map(sketches.map((s) => [s.sketch_id, s.version_no]))

  if (timeline.error) return <Problem error={timeline.error} />
  if (!timeline.data) return <Loading what="history" />
  return (
    <div className="grid gap-8 lg:grid-cols-[1fr_18rem]">
      <ol className="sheet divide-y divide-rule">
        {timeline.data.map((event, i) => (
          <li key={i} className="grid gap-x-6 gap-y-1 px-5 py-4 sm:grid-cols-[10.5rem_1fr]">
            <time dateTime={event.time} className="text-sm text-lead sm:pt-0.5">{formatTime(event.time)}</time>
            <div className="min-w-0">
              <h2 className="text-base">
                {event.attribute_id ? <Link to={`attributes/${event.attribute_id}`} className="link">{event.title}</Link> : event.title}
              </h2>
              {event.text && event.kind !== 'case' && (
                <p className="mt-0.5 max-w-prose whitespace-pre-line break-words">{event.text}</p>
              )}
              {event.sketch_ids.length > 0 && (
                <ul className="mt-2 flex flex-wrap gap-3">
                  {event.sketch_ids.map((id) => (
                    <li key={id} className="w-24">
                      <Link to={`sketches/${id}`} className="relative block border border-rule hover:border-ink">
                        <SketchImage sketchId={id} version={numbers.get(id) ?? 0} thumb />
                        <span className="absolute left-0 top-0"><Marker number={numbers.get(id) ?? 0} size="small" /></span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </li>
        ))}
      </ol>
      <aside className="space-y-6">
        {item.can_edit && (
          <section>
            <h2 className="mb-2">Next step</h2>
            <NextStep events={timeline.data} />
          </section>
        )}
        <section>
          <h2 className="mb-1">Notes</h2>
          <p className="whitespace-pre-line break-words">{item.notes || <span className="text-lead">No notes</span>}</p>
        </section>
      </aside>
    </div>
  )
}

function NextStep({ events }: { events: TimelineEvent[] }) {
  const { case: item } = useCase()
  const lastOf = (kind: TimelineEvent['kind']) => events.map((e) => e.kind).lastIndexOf(kind)
  if (item.final_sketch_id !== null && lastOf('report') > lastOf('final')) {
    return (
      <p className="text-lead">
        The report of the final sketch is ready. {item.status === 'closed' ? 'The case is closed.' : 'Set the status to Closed when the case is finished.'}{' '}
        <Link to="report" className="link">Open the report</Link>
      </p>
    )
  }
  const [to, label, why] =
    item.descriptions === 0
      ? ['describe', 'Describe the face', 'Type what the witness says or fill in the guided form.']
      : item.sketches === 0
        ? ['attributes', 'Check the attributes', 'Confirm what was understood, then draw the first sketches.']
        : item.final_sketch_id === null
          ? ['sketches', 'Refine or choose a sketch', 'Correct single features with the witness, then mark the best version as final.']
          : ['report', 'Create the report', 'Export the final sketch with the case details as a PDF.']
  return (
    <>
      <p className="mb-3 text-lead">{why}</p>
      <Link to={to} className="button button-main">{label}</Link>
    </>
  )
}
