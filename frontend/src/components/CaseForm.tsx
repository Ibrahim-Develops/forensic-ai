import { useState, type FormEvent } from 'react'
import { api } from '../lib/api'
import { today } from '../lib/format'
import { useAction } from '../lib/hooks'
import type { Case } from '../lib/types'
import { Button, Dialog, Field, Problem } from './ui'

/** Create a case, or change the details of an existing one. */
export function CaseForm({ existing, onClose, onSaved }: { existing?: Case; onClose: () => void; onSaved: (saved: Case) => void }) {
  const [values, setValues] = useState({
    case_no: existing?.case_no ?? '',
    title: existing?.title ?? '',
    case_date: existing?.case_date ?? today(),
    notes: existing?.notes ?? '',
  })
  const set = (key: keyof typeof values) => (event: { target: { value: string } }) =>
    setValues((old) => ({ ...old, [key]: event.target.value }))

  const save = useAction(async () =>
    onSaved(existing ? await api.patch<Case>(`/cases/${existing.case_id}`, values) : await api.post<Case>('/cases', values)),
  )
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void save.run()
  }

  return (
    <Dialog title={existing ? 'Edit case details' : 'New case'} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Problem error={save.error} />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Case number">
            {(p) => <input {...p} required maxLength={60} className="field font-mono" value={values.case_no} onChange={set('case_no')} />}
          </Field>
          <Field label="Date">
            {(p) => <input {...p} type="date" required className="field" value={values.case_date} onChange={set('case_date')} />}
          </Field>
        </div>
        <Field label="Title">
          {(p) => <input {...p} required maxLength={200} className="field" value={values.title} onChange={set('title')} />}
        </Field>
        <Field label="Notes (optional)">
          {(p) => <textarea {...p} rows={4} maxLength={4000} className="field" value={values.notes} onChange={set('notes')} />}
        </Field>
        <Button type="submit" look="main" busy={save.busy}>{existing ? 'Save details' : 'Create case'}</Button>
      </form>
    </Dialog>
  )
}
