import { useEffect, useImperativeHandle, useRef, useState, type PointerEvent, type ReactNode, type Ref } from 'react'

/** Everything that was done to the marked area, so that each step can be undone. */
export type AreaStep =
  | { kind: 'stroke'; erase: boolean; width: number; points: [number, number][] }
  | { kind: 'area'; picture: ImageBitmap }

export interface BrushHandle {
  /** The marked area as a black and white PNG (white may change), or null if nothing is marked. */
  mask: () => string | null
}

interface Props {
  size: number // width and height of the sketch in pixels
  steps: AreaStep[]
  onSteps: (steps: AreaStep[]) => void
  brush: number // diameter in sketch pixels
  erase: boolean
  ref: Ref<BrushHandle>
  children: ReactNode // the sketch underneath
}

function paint(context: CanvasRenderingContext2D, size: number, steps: AreaStep[]) {
  context.clearRect(0, 0, size, size)
  for (const step of steps) {
    if (step.kind === 'area') {
      context.globalCompositeOperation = 'source-over'
      context.drawImage(step.picture, 0, 0, size, size)
      continue
    }
    context.globalCompositeOperation = step.erase ? 'destination-out' : 'source-over'
    context.strokeStyle = '#ffffff'
    context.lineWidth = step.width
    context.lineCap = context.lineJoin = 'round'
    context.beginPath()
    const [first, ...rest] = step.points
    if (!first) continue
    context.moveTo(...first)
    for (const point of rest.length ? rest : [first]) context.lineTo(...point)
    context.stroke()
  }
  context.globalCompositeOperation = 'source-over'
}

/** Paint over the part of a sketch that should be redrawn (FR-REF-02). */
export function BrushArea({ size, steps, onSteps, brush, erase, ref, children }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const drawing = useRef<AreaStep | null>(null)
  const [pointer, setPointer] = useState<{ x: number; y: number } | null>(null)

  useEffect(() => {
    const context = canvas.current?.getContext('2d')
    if (context) paint(context, size, steps)
  }, [size, steps])

  useImperativeHandle(ref, () => ({
    mask: () => {
      const context = canvas.current?.getContext('2d')
      if (!context) return null
      const { data } = context.getImageData(0, 0, size, size)
      let marked = false
      for (let i = 3; i < data.length && !marked; i += 4) marked = data[i]! > 127
      if (!marked) return null
      const copy = document.createElement('canvas')
      copy.width = copy.height = size
      const out = copy.getContext('2d')!
      out.fillStyle = '#000000'
      out.fillRect(0, 0, size, size)
      out.drawImage(context.canvas, 0, 0)
      return copy.toDataURL('image/png')
    },
  }))

  const position = (event: PointerEvent): [number, number] => {
    const box = canvas.current!.getBoundingClientRect()
    return [((event.clientX - box.left) / box.width) * size, ((event.clientY - box.top) / box.height) * size]
  }
  const start = (event: PointerEvent) => {
    if (event.button !== 0) return
    event.currentTarget.setPointerCapture(event.pointerId)
    drawing.current = { kind: 'stroke', erase, width: brush, points: [position(event)] }
    paint(canvas.current!.getContext('2d')!, size, [...steps, drawing.current])
  }
  const move = (event: PointerEvent) => {
    const [x, y] = position(event)
    setPointer({ x: x / size, y: y / size })
    if (drawing.current?.kind !== 'stroke') return
    drawing.current.points.push([x, y])
    paint(canvas.current!.getContext('2d')!, size, [...steps, drawing.current])
  }
  const stop = () => {
    if (drawing.current) onSteps([...steps, drawing.current])
    drawing.current = null
  }

  return (
    <div className="relative">
      {children}
      {/* The sketch is square. The band with the notice below it cannot be painted */}
      <div className="absolute inset-x-0 top-0 aspect-square touch-none cursor-none overflow-hidden" onPointerDown={start} onPointerMove={move} onPointerUp={stop} onPointerCancel={stop} onPointerLeave={() => setPointer(null)}>
        <canvas ref={canvas} width={size} height={size} className="h-full w-full opacity-60" style={{ filter: 'brightness(0) saturate(100%) invert(78%) sepia(62%) saturate(1500%) hue-rotate(2deg)' }} aria-hidden="true" />
        {pointer && (
          <span
            className={`pointer-events-none absolute rounded-full border-2 border-ink ring-1 ring-sheet ${erase ? 'border-dashed' : ''}`}
            style={{ left: `${pointer.x * 100}%`, top: `${pointer.y * 100}%`, width: `${(brush / size) * 100}%`, height: `${(brush / size) * 100}%`, transform: 'translate(-50%, -50%)' }}
          />
        )}
      </div>
    </div>
  )
}

/** Turns a black and white picture from the server into one that is transparent where it was black. */
export async function areaFromMask(blob: Blob): Promise<AreaStep> {
  const bitmap = await createImageBitmap(blob)
  const canvas = document.createElement('canvas')
  canvas.width = bitmap.width
  canvas.height = bitmap.height
  const context = canvas.getContext('2d')!
  context.drawImage(bitmap, 0, 0)
  const picture = context.getImageData(0, 0, canvas.width, canvas.height)
  for (let i = 0; i < picture.data.length; i += 4) {
    picture.data[i + 3] = picture.data[i]! > 127 ? 255 : 0
    picture.data[i] = picture.data[i + 1] = picture.data[i + 2] = 255
  }
  return { kind: 'area', picture: await createImageBitmap(picture) }
}
