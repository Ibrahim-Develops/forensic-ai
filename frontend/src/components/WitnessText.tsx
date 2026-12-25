import type { ReactNode } from 'react'
import type { Evidence, Schema } from '../lib/types'

type Piece = Pick<Evidence, 'start' | 'end' | 'feature'>

/** Cuts the text where highlights start and end. Overlapping highlights are merged. */
function split(text: string, evidence: Piece[]): { text: string; feature: string | null }[] {
  const out: { text: string; feature: string | null }[] = []
  let at = 0
  for (const e of [...evidence].sort((a, b) => a.start - b.start || b.end - a.end)) {
    if (e.end <= at || e.start >= text.length) continue
    const start = Math.max(at, e.start)
    if (start > at) out.push({ text: text.slice(at, start), feature: null })
    out.push({ text: text.slice(start, e.end), feature: e.feature })
    at = e.end
  }
  if (at < text.length) out.push({ text: text.slice(at), feature: null })
  return out
}

/** The witness's words with everything that was understood marked in yellow. */
export function MarkedText({ text, evidence, active, schema }: { text: string; evidence: Evidence[]; active?: string | null; schema?: Schema }) {
  const label = (key: string) => schema?.features.find((f) => f.key === key)?.label ?? key
  return (
    <>
      {split(text, evidence).map((piece, i): ReactNode =>
        piece.feature ? (
          <mark key={i} title={schema && label(piece.feature)} className={`rounded-sm text-inherit ${piece.feature === active ? 'bg-marker' : 'bg-marker-pale shadow-[inset_0_-2px_0_#f6c700]'}`}>
            {piece.text}
          </mark>
        ) : (
          piece.text
        ),
      )}
    </>
  )
}

interface FieldProps {
  id: string
  value: string
  onChange: (value: string) => void
  evidence: Evidence[]
  active?: string | null
  inputRef: React.RefObject<HTMLTextAreaElement | null>
  'aria-describedby'?: string
}

/**
 * A text field that marks the understood words while typing. The marks are drawn on a copy of
 * the text that lies exactly behind the transparent field, which also makes the field grow.
 */
export function WitnessField({ value, onChange, evidence, active, inputRef, ...rest }: FieldProps) {
  const shared = 'col-start-1 row-start-1 whitespace-pre-wrap break-words px-4 py-3 text-lg leading-8'
  return (
    <div className="grid min-h-[15rem] border border-lead bg-sheet">
      <div aria-hidden="true" className={`${shared} pointer-events-none text-transparent`}>
        <MarkedText text={value} evidence={evidence} active={active} />{'\n '}
      </div>
      <textarea
        {...rest}
        ref={inputRef}
        value={value}
        maxLength={4000}
        onChange={(e) => onChange(e.target.value)}
        className={`${shared} m-0 block h-full w-full resize-none overflow-hidden border-0 bg-transparent text-ink placeholder:text-lead`}
        placeholder="For example: He was around 35, with an oval face, short curly black hair and a thin moustache."
      />
    </div>
  )
}
