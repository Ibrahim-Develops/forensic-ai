import type { OutlineLine } from '../lib/types'

interface Props {
  lines: OutlineLine[]
  /** Features that nobody has described. They are drawn dashed and pale. */
  missing?: string[]
  /** A feature to point out, for example while the user reads about it. */
  active?: string | null
  className?: string
  label?: string
}

const toPath = (points: [number, number][]) => `M${points.map(([x, y]) => `${x * 100} ${y * 100}`).join('L')}`

// Several schema fields describe the same part of the drawing
export const PART: Record<string, string> = {
  hair_length: 'hair',
  hair_type: 'hair',
  hair_colour: 'hair',
  hair_style: 'hair',
  age_range: 'face_shape',
  gender: 'face_shape',
}

/**
 * The outline of the face as described so far. Parts that the witness has not described
 * yet are dashed, so a gap in the description is also a gap in the picture.
 */
export function FaceMap({ lines, missing = [], active, className = '', label }: Props) {
  const gaps = new Set(missing)
  // Hair counts as described as soon as its length or type is known
  if (gaps.has('hair_length') && gaps.has('hair_type')) gaps.add('hair')
  if (gaps.has('face_shape')) gaps.add('body')
  const marked = active ? (PART[active] ?? active) : null

  return (
    <svg viewBox="0 0 100 100" className={className} role="img" aria-label={label ?? 'Outline of the face as described so far'}>
      {marked &&
        lines
          .filter((line) => line.feature === marked)
          .map((line, i) => (
            <path key={i} d={toPath(line.points)} className="stroke-marker" strokeWidth={line.width * 100 + 2.4} fill="none" strokeLinecap="round" strokeLinejoin="round" />
          ))}
      {lines.map((line, i) => {
        const gap = gaps.has(line.feature)
        return (
          <path
            key={i}
            d={toPath(line.points)}
            fill="none"
            strokeLinecap="round"
            strokeLinejoin="round"
            className={gap ? 'stroke-lead' : 'stroke-ink'}
            strokeWidth={gap ? 0.3 : Math.max(0.45, line.width * 85)}
            strokeDasharray={gap ? '1.1 1.1' : undefined}
          />
        )
      })}
    </svg>
  )
}

/** The outline drawing itself, line after line, for the sign-in page. */
export function DrawingFace({ lines, className = '' }: { lines: OutlineLine[]; className?: string }) {
  return (
    <svg viewBox="0 0 100 100" className={`draws-itself ${className}`} aria-hidden="true">
      {lines.map((line, i) => (
        <path
          key={i}
          d={toPath(line.points)}
          pathLength={1}
          fill="none"
          stroke="currentColor"
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth={Math.max(0.35, line.width * 70)}
          style={{ '--order': i } as React.CSSProperties}
        />
      ))}
    </svg>
  )
}
