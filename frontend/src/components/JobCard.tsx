import { api } from '../lib/api'
import { formatWait } from '../lib/format'
import { useAction, useData, useInterval } from '../lib/hooks'
import type { Job, WorkerInfo } from '../lib/types'
import { Button, Problem } from './ui'

/** One request for sketches: waiting, being drawn, or failed (FR-GEN-04). */
export function JobCard({ job, canEdit, onChanged }: { job: Job; canEdit: boolean; onChanged: () => void }) {
  const retry = useAction(async () => {
    await api.post(`/jobs/${job.job_id}/retry`)
    onChanged()
  })
  const cancel = useAction(async () => {
    await api.post(`/jobs/${job.job_id}/cancel`)
    onChanged()
  })

  const failed = job.status === 'failed'
  const queued = job.status === 'queued'
  // Without the drawing program the queue does not move, so no waiting time is promised
  const worker = useData<WorkerInfo>(queued ? '/worker' : null)
  useInterval(worker.reload, queued ? 5000 : null)
  const offline = queued && worker.data?.online === false
  const current = Math.min(job.sketch_ids.length + 1, job.total)
  const title = failed
    ? 'The sketch could not be drawn'
    : queued
      ? job.jobs_ahead === 0 ? 'Next in the queue' : `Waiting, ${job.jobs_ahead} ${job.jobs_ahead === 1 ? 'request' : 'requests'} ahead`
      : job.total > 1 ? `Drawing sketch ${current} of ${job.total}` : 'Drawing the new version'

  return (
    <section className={`sheet border-l-4 p-5 ${failed ? 'border-alert' : 'border-marker'}`} aria-label="Drawing">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div role="status">
          <h2>{title}</h2>
          {failed ? (
            <p className="mt-1 max-w-prose">{job.error} Versions that were already finished are kept.</p>
          ) : (
            !offline && <p className="mt-1 text-lead">Ready in {formatWait(job.wait_seconds)}</p>
          )}
        </div>
        {canEdit && (
          <div className="flex gap-2">
            {failed && <Button small look="main" busy={retry.busy} onClick={() => void retry.run()}>Try again</Button>}
            <Button small busy={cancel.busy} onClick={() => void cancel.run()}>{failed ? 'Dismiss' : 'Cancel'}</Button>
          </div>
        )}
      </div>
      {!failed && (
        <div className="mt-4 h-2 bg-bench" role="progressbar" aria-valuenow={job.progress} aria-valuemin={0} aria-valuemax={100} aria-label="Progress">
          <div className="h-full bg-ink transition-[width] duration-700" style={{ width: `${job.progress}%` }} />
        </div>
      )}
      {offline && (
        <p className="mt-3 border-l-4 border-marker bg-marker-pale px-3 py-2">
          The drawing program is not running or is still starting. Your request stays in the queue and is drawn as soon as it runs.
        </p>
      )}
      <div className="mt-3 empty:hidden"><Problem error={retry.error ?? cancel.error} /></div>
    </section>
  )
}
