import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from './api'

export const messageOf = (error: unknown) =>
  error instanceof ApiError ? error.message : 'Something went wrong. Reload the page and try again.'

interface Loaded<T> {
  data?: T
  error?: string
  status?: number
}

/** Load JSON from the backend. What was loaded before stays on screen while it is fetched again. */
export function useData<T>(path: string | null) {
  const [loaded, setLoaded] = useState<Record<string, Loaded<T>>>({})
  const [count, setCount] = useState(0)

  useEffect(() => {
    if (path === null) return
    const stop = new AbortController()
    api.get<T>(path, stop.signal).then(
      (data) => setLoaded((old) => ({ ...old, [path]: { data } })),
      (error: unknown) => {
        if (stop.signal.aborted) return
        const status = error instanceof ApiError ? error.status : undefined
        setLoaded((old) => ({ ...old, [path]: { data: old[path]?.data, error: messageOf(error), status } }))
      },
    )
    return () => stop.abort()
  }, [path, count])

  const current = path === null ? undefined : loaded[path]
  return {
    data: current?.data,
    error: current?.error,
    status: current?.status,
    loading: path !== null && !current,
    reload: useCallback(() => setCount((n) => n + 1), []),
    /** Use an answer that is already here, for this path or for the one the page moves to next. */
    setData: useCallback((data: T, forPath = path) => {
      if (forPath !== null) setLoaded((old) => ({ ...old, [forPath]: { data } }))
    }, [path]),
  }
}

/** Run an action that the user started, with "busy" and "error" to show next to the button. */
export function useAction<A extends unknown[]>(action: (...args: A) => Promise<void>) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const latest = useRef(action)
  useEffect(() => {
    latest.current = action
  })
  const run = useCallback(async (...args: A) => {
    setBusy(true)
    setError(null)
    try {
      await latest.current(...args)
    } catch (problem) {
      setError(messageOf(problem))
    } finally {
      setBusy(false)
    }
  }, [])
  return { run, busy, error, setError }
}

export function useInterval(action: () => void, milliseconds: number | null) {
  const latest = useRef(action)
  useEffect(() => {
    latest.current = action
  })
  useEffect(() => {
    if (milliseconds === null) return
    const timer = setInterval(() => latest.current(), milliseconds)
    return () => clearInterval(timer)
  }, [milliseconds])
}

export function useDebounced<T>(value: T, milliseconds: number): T {
  const [late, setLate] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setLate(value), milliseconds)
    return () => clearTimeout(timer)
  }, [value, milliseconds])
  return late
}

export function useTitle(title: string) {
  useEffect(() => {
    document.title = title ? `${title} | Forensic AI` : 'Forensic AI'
  }, [title])
}
