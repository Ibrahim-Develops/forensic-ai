import { useEffect, useId, useRef, type ComponentProps, type ReactNode } from 'react'
import { STATUS } from '../lib/format'
import type { CaseStatus } from '../lib/types'

// Full class names: Tailwind leaves out styles whose names it cannot find in the source
const LOOK = { main: 'button-main', plain: 'button-plain', danger: 'button-danger' }
const MARKER = { small: 'marker-small', large: 'marker-large' }

type ButtonProps = ComponentProps<'button'> & { look?: keyof typeof LOOK; small?: boolean; busy?: boolean }

export function Button({ look = 'plain', small, busy, className = '', children, ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      {...rest}
      disabled={rest.disabled || busy}
      aria-busy={busy || undefined}
      className={`button ${LOOK[look]} ${small ? 'button-small' : ''} ${className}`}
    >
      {busy && <Spinner />}
      {children}
    </button>
  )
}

export const Spinner = () => (
  <svg className="turning h-4 w-4 shrink-0" viewBox="0 0 16 16" fill="none" aria-hidden="true">
    <circle cx="8" cy="8" r="6.5" stroke="currentColor" strokeOpacity="0.3" strokeWidth="2.5" />
    <path d="M8 1.5A6.5 6.5 0 0 1 14.5 8" stroke="currentColor" strokeWidth="2.5" />
  </svg>
)

export const Loading = ({ what }: { what: string }) => (
  <p role="status" className="flex items-center gap-2 py-8 text-lead">
    <Spinner /> Loading {what}
  </p>
)

/** A message about a problem, a warning or a success. */
export function Notice({ kind = 'alert', children }: { kind?: 'alert' | 'warn' | 'good' | 'plain'; children: ReactNode }) {
  const look = {
    alert: 'border-alert bg-alert-pale',
    warn: 'border-marker bg-marker-pale',
    good: 'border-good bg-good-pale',
    plain: 'border-lead bg-bench-light',
  }[kind]
  return (
    <div role={kind === 'alert' ? 'alert' : 'status'} className={`border-l-4 px-4 py-3 ${look}`}>
      {children}
    </div>
  )
}

export const Problem = ({ error }: { error: string | null | undefined }) =>
  error ? <Notice kind="alert">{error}</Notice> : null

/** A label with its control. `children` receives the id that connects the two. */
export function Field({
  label,
  hint,
  children,
  className = '',
}: {
  label: string
  hint?: ReactNode
  children: (props: { id: string; 'aria-describedby'?: string }) => ReactNode
  className?: string
}) {
  const id = useId()
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block font-medium">
        {label}
      </label>
      {children({ id, 'aria-describedby': hint ? `${id}-hint` : undefined })}
      {hint && (
        <p id={`${id}-hint`} className="mt-1 text-sm text-lead">
          {hint}
        </p>
      )}
    </div>
  )
}

/** A checkbox or radio button that is only visible as the label around it, which must be "relative". */
export const HiddenChoice = (props: ComponentProps<'input'>) => (
  <>
    <input {...props} className="peer sr-only" />
    <span
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 z-10 peer-focus-visible:outline peer-focus-visible:outline-[3px] peer-focus-visible:outline-marker peer-focus-visible:ring-1 peer-focus-visible:ring-ink"
    />
  </>
)

/** The version number, drawn like the numbered markers placed beside evidence. */
export const Marker = ({ number, size }: { number: number; size?: keyof typeof MARKER }) => (
  <span className={`marker ${size ? MARKER[size] : ''}`}>
    <span className="sr-only">Version </span>
    {number}
  </span>
)

export const StatusTag = ({ status }: { status: CaseStatus }) => (
  <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-sm">
    <svg viewBox="0 0 10 10" className="h-2.5 w-2.5" aria-hidden="true">
      <circle cx="5" cy="5" r="4" stroke="currentColor" strokeWidth="1.6" fill={status === 'closed' ? 'currentColor' : 'none'} />
      {status === 'in_review' && <path d="M5 1a4 4 0 0 1 0 8z" fill="currentColor" />}
    </svg>
    {STATUS[status]}
  </span>
)

/** A modal dialog. The browser keeps the keyboard inside it and closes it on Escape. */
export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const heading = useId()
  useEffect(() => {
    dialog.current?.showModal()
    // The browser would choose the close button, because it comes first
    dialog.current?.querySelector<HTMLElement>('input, select, textarea')?.focus()
  }, [])
  return (
    <dialog
      ref={dialog}
      aria-labelledby={heading}
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && dialog.current?.close()}
      className="m-auto w-[min(34rem,calc(100vw-2rem))] border border-ink bg-sheet p-0 text-ink backdrop:bg-ink/60"
    >
      <div className="p-6">
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 id={heading}>{title}</h2>
          <button type="button" className="-mr-2 -mt-2 p-2" onClick={() => dialog.current?.close()}>
            <span className="sr-only">Close</span>
            <svg viewBox="0 0 16 16" className="h-4 w-4" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="M2 2l12 12M14 2L2 14" />
            </svg>
          </button>
        </div>
        {children}
      </div>
    </dialog>
  )
}

export function Pages({ page, size, total, onPage }: { page: number; size: number; total: number; onPage: (page: number) => void }) {
  const last = Math.max(1, Math.ceil(total / size))
  if (last === 1) return null
  return (
    <nav aria-label="Pages" className="flex items-center justify-end gap-3 pt-4">
      <Button small disabled={page <= 1} onClick={() => onPage(page - 1)}>
        Previous
      </Button>
      <span className="text-sm">
        Page {page} of {last}
      </span>
      <Button small disabled={page >= last} onClick={() => onPage(page + 1)}>
        Next
      </Button>
    </nav>
  )
}
