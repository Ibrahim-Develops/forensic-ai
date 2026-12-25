import { useEffect, useState } from 'react'
import { sketchImage } from '../lib/api'
import { messageOf } from '../lib/hooks'

interface Props {
  sketchId: number
  /** 0 when the number is not known, as in the list of cases. */
  version: number
  thumb?: boolean
  className?: string
  onReady?: () => void
}

/**
 * A sketch from the server. The picture always carries the AI notice in a band below the
 * drawing: 512 pixels wide becomes 512 + 56 high, so the space is reserved before it loads.
 */
export function SketchImage({ sketchId, version, thumb = false, className = '', onReady }: Props) {
  const [image, setImage] = useState<{ id: number; address?: string; error?: string }>({ id: 0 })

  useEffect(() => {
    let wanted = true
    sketchImage(sketchId, thumb).then(
      (address) => wanted && setImage({ id: sketchId, address }),
      (error: unknown) => wanted && setImage({ id: sketchId, error: messageOf(error) }),
    )
    return () => {
      wanted = false
    }
  }, [sketchId, thumb])

  const current = image.id === sketchId ? image : undefined
  if (current?.error)
    return <div className={`flex aspect-[512/568] items-center justify-center bg-sheet p-4 text-center text-sm text-alert ${className}`}>{current.error}</div>
  return (
    <img
      src={current?.address}
      alt={`${version ? `Version ${version}` : 'Newest sketch'}, AI-generated sketch for investigative support only`}
      className={`block aspect-[512/568] w-full bg-sheet ${current?.address ? '' : 'invisible'} ${className}`}
      draggable={false}
      onLoad={onReady}
    />
  )
}
