import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { SketchImage } from '../components/SketchImage'
import { Button, HiddenChoice, Loading, Marker, Problem } from '../components/ui'
import { api, download } from '../lib/api'
import { useCase } from '../lib/case'
import { formatTime } from '../lib/format'
import { messageOf, useAction, useData } from '../lib/hooks'
import type { Report, Sketch } from '../lib/types'

/** Put the final sketch and the history into a PDF (FR-REP-01). */
export function ReportPage() {
  const { case: item, sketches } = useCase()
  const reports = useData<Report[]>(`/cases/${item.case_id}/reports`)
  const [open, setOpen] = useState<number | null>(null)
  const final = sketches.find((s) => s.is_final)
  const shown = open ?? reports.data?.[0]?.report_id ?? null

  if (reports.error) return <Problem error={reports.error} />
  if (!reports.data) return <Loading what="reports" />
  return (
    <div className="grid gap-6 lg:grid-cols-[23rem_minmax(0,1fr)]">
      <div className="space-y-6">
        {item.can_edit && (
          <section className="sheet space-y-4 p-5">
            <h2>New report</h2>
            {final ? (
              <NewReport final={final} onCreated={(id) => { reports.reload(); setOpen(id) }} />
            ) : (
              <>
                <p>Mark one version as the final sketch first. The report is built around it.</p>
                <Link to={sketches.length > 1 ? '../compare' : '../sketches'} className="button button-main">Choose the final sketch</Link>
              </>
            )}
          </section>
        )}
        <section>
          <h2 className="mb-2">Reports</h2>
          {reports.data.length === 0 ? (
            <p className="text-lead">No report yet</p>
          ) : (
            <ul className="sheet divide-y divide-rule">
              {reports.data.map((r) => (
                <li key={r.report_id}>
                  <button type="button" aria-pressed={shown === r.report_id} onClick={() => setOpen(r.report_id)} className={`flex w-full items-center gap-3 px-4 py-3 text-left ${shown === r.report_id ? 'bg-ink text-sheet' : 'hover:bg-bench-light'}`}>
                    <Marker number={r.version_no} size="small" />
                    <span>
                      <span className="block font-medium">Report {r.report_id}</span>
                      <span className={`block text-sm ${shown === r.report_id ? 'text-bench' : 'text-lead'}`}>{formatTime(r.created_at)}, {r.prepared_by}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
      {shown !== null ? <Preview key={shown} reportId={shown} /> : (
        <div className="flex min-h-[20rem] items-center justify-center border border-dashed border-lead px-6 text-center text-lead">The report will be shown here</div>
      )}
    </div>
  )
}

function NewReport({ final, onCreated }: { final: Sketch; onCreated: (id: number) => void }) {
  const { case: item, sketches } = useCase()
  const others = sketches.filter((s) => s.sketch_id !== final.sketch_id)
  // The versions that led to the final one are the usual choice
  const [include, setInclude] = useState<number[]>(() => {
    const path: number[] = []
    for (let s = sketches.find((x) => x.sketch_id === final.parent_id); s; s = sketches.find((x) => x.sketch_id === s!.parent_id)) path.push(s.sketch_id)
    return path
  })
  const create = useAction(async () => {
    const report = await api.post<Report>(`/cases/${item.case_id}/reports`, { include })
    onCreated(report.report_id)
  })
  return (
    <>
      <div className="flex items-center gap-4">
        <span className="w-20 shrink-0 border border-rule"><SketchImage sketchId={final.sketch_id} version={final.version_no} thumb /></span>
        <p><Marker number={final.version_no} /> <span className="mt-1 block font-medium">Final sketch</span></p>
      </div>
      {others.length > 0 && (
        <fieldset>
          <legend className="mb-2 font-medium">Earlier versions to include</legend>
          <div className="grid max-h-[18rem] grid-cols-4 gap-2 overflow-y-auto p-0.5">
            {others.map((s) => {
              const on = include.includes(s.sketch_id)
              return (
                <label key={s.sketch_id} className={`relative block cursor-pointer border-2 ${on ? 'border-ink' : 'border-transparent opacity-60 hover:opacity-100'}`}>
                  <HiddenChoice type="checkbox" checked={on} onChange={() => setInclude(on ? include.filter((i) => i !== s.sketch_id) : [...include, s.sketch_id])} />
                  <SketchImage sketchId={s.sketch_id} version={s.version_no} thumb />
                  <span className="absolute left-0 top-0"><Marker number={s.version_no} size="small" /></span>
                </label>
              )
            })}
          </div>
        </fieldset>
      )}
      <Problem error={create.error} />
      <Button look="main" busy={create.busy} onClick={() => void create.run()}>Create report</Button>
    </>
  )
}

function Preview({ reportId }: { reportId: number }) {
  const [state, setState] = useState<{ address?: string; error?: string }>({})
  useEffect(() => {
    const stop = new AbortController()
    let address: string | undefined
    api.blob(`/reports/${reportId}/file`, stop.signal).then(
      (blob) => {
        address = URL.createObjectURL(blob)
        setState({ address })
      },
      (error: unknown) => !stop.signal.aborted && setState({ error: messageOf(error) }),
    )
    return () => {
      stop.abort()
      if (address) URL.revokeObjectURL(address)
    }
  }, [reportId])
  const save = useAction(() => download(`/reports/${reportId}/file?download=true`))

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2>Report {reportId}</h2>
        <Button look="main" busy={save.busy} onClick={() => void save.run()}>Download PDF</Button>
      </div>
      <Problem error={state.error ?? save.error} />
      {state.address ? (
        <iframe title={`Preview of report ${reportId}`} src={`${state.address}#toolbar=0&navpanes=0&view=FitH`} className="h-[min(85vh,72rem)] w-full border border-rule bg-sheet" />
      ) : (
        !state.error && <Loading what="report" />
      )}
    </section>
  )
}
