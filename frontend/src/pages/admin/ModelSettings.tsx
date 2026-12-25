import { useState, type FormEvent } from 'react'
import { Button, Field, Loading, Notice, Problem } from '../../components/ui'
import { api } from '../../lib/api'
import { formatTime, METHOD } from '../../lib/format'
import { useAction, useData, useInterval, useTitle } from '../../lib/hooks'
import type { ModelSettings, Performance } from '../../lib/types'

/** Settings for every new sketch (FR-ADM-03), and how long drawing really takes here. */
export function ModelSettingsPage() {
  useTitle('Image model')
  const settings = useData<ModelSettings>('/admin/settings')
  if (settings.error) return <Problem error={settings.error} />
  if (!settings.data) return <Loading what="settings" />
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-8 lg:grid-cols-[24rem_minmax(0,1fr)]">
      <SettingsForm saved={settings.data} onSaved={settings.setData} />
      <Times />
    </div>
  )
}

function SettingsForm({ saved, onSaved }: { saved: ModelSettings; onSaved: (s: ModelSettings) => void }) {
  const [values, setValues] = useState(saved)
  const [done, setDone] = useState(false)
  const set = (changes: Partial<ModelSettings>) => {
    setValues((old) => ({ ...old, ...changes }))
    setDone(false)
  }
  const save = useAction(async () => {
    const { image_model, image_size, num_variants, steps, guidance, front_face_guide } = values
    onSaved(await api.put<ModelSettings>('/admin/settings', { image_model, image_size, num_variants, steps, guidance, front_face_guide }))
    setDone(true)
  })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void save.run()
  }
  const model = values.models.find((m) => m.id === values.image_model)
  const number = (key: 'num_variants' | 'steps' | 'guidance', label: string, min: number, max: number, step: number, hint: string) => (
    <Field label={label} hint={hint}>
      {(p) => <input {...p} type="number" required min={min} max={max} step={step} className="field !w-28" value={Number.isNaN(values[key]) ? '' : values[key]} onChange={(e) => set({ [key]: e.target.valueAsNumber })} />}
    </Field>
  )

  return (
    <form onSubmit={submit} className="sheet space-y-5 p-6">
      <h2>Settings for new sketches</h2>
      <Field label="Model" hint={model && `${model.note} Licence: ${model.licence}.`}>
        {(p) => (
          <select {...p} className="field" value={values.image_model} onChange={(e) => set({ image_model: e.target.value })}>
            {values.models.map((m) => <option key={m.id} value={m.id} disabled={!m.installed}>{m.label}{!m.installed && ' (not downloaded)'}</option>)}
          </select>
        )}
      </Field>
      <Field label="Image size" hint="768 shows finer lines but takes about four times as long.">
        {(p) => (
          <select {...p} className="field !w-40" value={values.image_size} onChange={(e) => set({ image_size: Number(e.target.value) as 512 | 768 })}>
            <option value={512}>512 × 512</option>
            <option value={768}>768 × 768</option>
          </select>
        )}
      </Field>
      {number('num_variants', 'Variants per request', 1, 8, 1, 'How many faces are drawn from one description.')}
      {number('steps', 'Steps', 10, 60, 1, 'More steps give cleaner lines and take longer.')}
      {number('guidance', 'Guidance', 1, 15, 0.5, 'How closely the drawing follows the description.')}
      <label className="flex items-start gap-3">
        <input type="checkbox" className="mt-1 h-4 w-4 accent-ink" checked={values.front_face_guide} disabled={!values.guide_installed && !values.front_face_guide} onChange={(e) => set({ front_face_guide: e.target.checked })} />
        <span>
          <span className="block font-medium">Front-face guide</span>
          <span className="block text-sm text-lead">Keeps every face centred and looking straight ahead, and puts scars and moles in the right place.</span>
        </span>
      </label>
      <Problem error={save.error} />
      {done && <Notice kind="good">Saved. The next sketches use these settings.</Notice>}
      <Button type="submit" look="main" busy={save.busy}>Save settings</Button>
    </form>
  )
}

function Times() {
  const performance = useData<Performance>('/admin/performance')
  useInterval(performance.reload, 10_000)
  if (performance.error) return <Problem error={performance.error} />
  if (!performance.data) return <Loading what="drawing times" />
  const { worker, jobs } = performance.data
  return (
    <div className="space-y-6">
      <section>
        <h2 className="mb-2">Drawing program</h2>
        {worker.online ? (
          <p>{worker.device}. {worker.state}. {worker.waiting === 0 ? 'Nothing is waiting.' : `${worker.waiting} waiting.`}</p>
        ) : (
          <Notice kind="warn">Not running. Requests stay in the queue until it is started.</Notice>
        )}
      </section>
      <section>
        <h2 className="mb-2">Measured drawing times</h2>
        {jobs.length === 0 ? (
          <p className="text-lead">Times appear here after the first sketch.</p>
        ) : (
          <div className="sheet scroll-x">
            <table className="table-plain min-w-[40rem]">
              <thead>
                <tr>
                  <th scope="col">Finished</th>
                  <th scope="col">Kind</th>
                  <th scope="col">Sketches</th>
                  <th scope="col">Size</th>
                  <th scope="col">Steps</th>
                  <th scope="col">Total</th>
                  <th scope="col">Per sketch</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((j) => (
                  <tr key={j.job_id}>
                    <td className="whitespace-nowrap">{formatTime(j.finished_at)}</td>
                    <td>{METHOD[j.kind]}</td>
                    <td>{j.images}</td>
                    <td>{j.size}</td>
                    <td>{j.steps}</td>
                    <td>{Math.round(j.seconds)} s</td>
                    <td>{Math.round(j.seconds / j.images)} s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
