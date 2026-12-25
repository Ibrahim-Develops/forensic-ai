import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'
import { useInterval } from './hooks'
import type { Job } from './types'

export const isActive = (job: Job) => job.status === 'queued' || job.status === 'running'

/**
 * The unfinished and failed jobs of a case. While something is being drawn it asks again every
 * 1.5 seconds and calls `onProgress` whenever a sketch is finished.
 */
export function useJobs(caseId: number, onProgress: () => void) {
  const [jobs, setJobs] = useState<Job[] | null>(null)
  const finished = useRef<string | null>(null)
  const latest = useRef(onProgress)
  useEffect(() => {
    latest.current = onProgress
  })

  const load = useCallback(async () => {
    try {
      const now = await api.get<Job[]>(`/cases/${caseId}/jobs`)
      // Which jobs exist and what they have drawn so far. A completed job leaves the list
      const state = now.map((j) => `${j.job_id}:${j.sketch_ids.length}`).join()
      if (finished.current !== null && finished.current !== state) latest.current()
      finished.current = state
      setJobs(now)
    } catch {
      // The next round tries again. A missing server is reported by the actions themselves
    }
  }, [caseId])

  useEffect(() => {
    finished.current = null
    void load()
  }, [load])
  useInterval(() => void load(), jobs?.some(isActive) ? 1500 : null)
  return { jobs: jobs ?? [], loaded: jobs !== null, reload: load }
}
