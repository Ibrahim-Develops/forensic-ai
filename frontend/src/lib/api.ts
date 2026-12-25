// Talks to the backend. Every request carries the login token, also for images and PDFs:
// files are never reachable by address alone (NFR-SEC-05).

const TOKEN = 'forensic-ai-token'

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

// The token lives in the session storage, so closing the browser signs the user out
export const token = {
  get: () => sessionStorage.getItem(TOKEN),
  set: (value: string) => sessionStorage.setItem(TOKEN, value),
  clear: () => sessionStorage.removeItem(TOKEN),
}

let onSignedOut: (message: string) => void = () => {}
/** Called when the backend no longer accepts the token. */
export const whenSignedOut = (handler: (message: string) => void) => {
  onSignedOut = handler
}

async function request(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  const headers: Record<string, string> = {}
  const current = token.get()
  if (current) headers.Authorization = `Bearer ${current}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'The server cannot be reached. Check that Forensic AI is running, then try again.')
  }
  if (response.ok) return response

  const detail = await response.json().then(
    (data: { detail?: unknown }) => (typeof data.detail === 'string' ? data.detail : null),
    () => null,
  )
  const message = detail ?? `The server answered with an error (${response.status}). Try again.`
  if (response.status === 401 && current) {
    token.clear()
    onSignedOut(message)
  }
  throw new ApiError(response.status, message)
}

async function json<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await request(method, path, body, signal)
  return (response.status === 204 ? undefined : await response.json()) as T
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => json<T>('GET', path, undefined, signal),
  post: <T>(path: string, body: unknown = {}, signal?: AbortSignal) => json<T>('POST', path, body, signal),
  put: <T>(path: string, body: unknown) => json<T>('PUT', path, body),
  patch: <T>(path: string, body: unknown) => json<T>('PATCH', path, body),
  delete: (path: string) => json<void>('DELETE', path),
  blob: async (path: string, signal?: AbortSignal) => (await request('GET', path, undefined, signal)).blob(),
}

export function query(params: Record<string, string | number | boolean | null | undefined>): string {
  const used = Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
  return used.length ? `?${new URLSearchParams(used.map(([k, v]) => [k, String(v)]))}` : ''
}

/** Save a file from the backend under the name that it suggests. */
export async function download(path: string): Promise<void> {
  const response = await request('GET', path)
  const name = /filename="([^"]+)"/.exec(response.headers.get('Content-Disposition') ?? '')?.[1] ?? 'download'
  const address = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = address
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(address), 10_000)
}

// -- images ------------------------------------------------------------------
// A finished sketch never changes, so each one is loaded only once
const images = new Map<string, Promise<string>>()

export function sketchImage(sketchId: number, thumb: boolean): Promise<string> {
  const path = `/sketches/${sketchId}/image${thumb ? '?thumb=true' : ''}`
  let address = images.get(path)
  if (!address) {
    address = api.blob(path).then((blob) => URL.createObjectURL(blob))
    address.catch(() => images.delete(path))
    images.set(path, address)
  }
  return address
}

export function forgetImages(): void {
  images.forEach((address) => address.then(URL.revokeObjectURL, () => {}))
  images.clear()
}
