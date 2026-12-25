import { useState } from 'react'
import { api } from '../lib/api'
import { useAction } from '../lib/hooks'
import type { Sketch } from '../lib/types'
import { Button, Dialog, Field, Problem } from './ui'

/** Choose the version that goes into the report (FR-VER-02). */
export function MarkFinal({ sketch, onDone, small }: { sketch: Sketch; onDone: () => void; small?: boolean }) {
  const [open, setOpen] = useState(false)
  const [notes, setNotes] = useState(sketch.reviewer_notes)
  const save = useAction(async () => {
    await api.post(`/sketches/${sketch.sketch_id}/final`, { notes })
    setOpen(false)
    onDone()
  })
  return (
    <>
      <Button small={small} onClick={() => setOpen(true)}>{sketch.is_final ? 'Final sketch, edit notes' : 'Mark as final'}</Button>
      {open && (
        <Dialog title={`Version ${sketch.version_no} as the final sketch`} onClose={() => setOpen(false)}>
          <form onSubmit={(e) => { e.preventDefault(); void save.run() }} className="space-y-4">
            <Field label="Reviewer notes (optional)" hint="For example how sure the witness was. The notes appear in the report.">
              {(p) => <textarea {...p} rows={4} maxLength={4000} className="field" value={notes} onChange={(e) => setNotes(e.target.value)} />}
            </Field>
            <Problem error={save.error} />
            <Button type="submit" look="main" busy={save.busy}>{sketch.is_final ? 'Save notes' : 'Mark as final'}</Button>
          </form>
        </Dialog>
      )}
    </>
  )
}
