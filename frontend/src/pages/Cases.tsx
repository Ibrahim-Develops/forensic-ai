import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { CaseForm } from '../components/CaseForm'
import { SketchImage } from '../components/SketchImage'
import { Button, Field, Loading, Pages, Problem, StatusTag } from '../components/ui'
import { query } from '../lib/api'
import { useUser } from '../lib/auth'
import { formatDate, STATUS } from '../lib/format'
import { useData, useDebounced, useTitle } from '../lib/hooks'
import type { Case } from '../lib/types'

const PAGE = 20

/** The dashboard: every case of the investigator, with search and filters (FR-CASE-02). */
export function Cases() {
  useTitle('Cases')
  const user = useUser()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [creating, setCreating] = useState(false)
  const [typed, setTyped] = useState(params.get('search') ?? '')
  const search = useDebounced(typed.trim(), 250)
  const page = Number(params.get('page') ?? 1)
  const filter = { status: params.get('status') ?? '', date_from: params.get('date_from') ?? '', date_to: params.get('date_to') ?? '' }

  // The filters are part of the address, so "back" and bookmarks keep them
  const set = (changes: Record<string, string>) =>
    setParams((old) => {
      const next = new URLSearchParams(old)
      for (const [key, value] of Object.entries({ page: '', ...changes })) value ? next.set(key, value) : next.delete(key)
      return next
    }, { replace: true })
  useEffect(() => {
    if (search !== (params.get('search') ?? '')) set({ search })
  }, [search])

  const cases = useData<{ items: Case[]; total: number }>(`/cases${query({ search, ...filter, page, page_size: PAGE })}`)
  const filtered = Boolean(search || filter.status || filter.date_from || filter.date_to)
  const isInvestigator = user.role === 'investigator'

  return (
    <>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1>{isInvestigator ? 'Your cases' : 'All cases'}</h1>
          {!isInvestigator && <p className="mt-1 text-lead">Administrators can look at cases but not change them.</p>}
        </div>
        {isInvestigator && <Button look="main" onClick={() => setCreating(true)}>New case</Button>}
      </div>

      <div role="search" className="sheet mb-5 grid grid-cols-2 gap-4 p-4 lg:grid-cols-[1fr_11rem_10rem_10rem_auto] lg:items-end">
        <Field label="Case number, title or date" className="col-span-2 sm:col-span-1">
          {(p) => <input {...p} type="search" className="field" value={typed} onChange={(e) => setTyped(e.target.value)} />}
        </Field>
        <Field label="Status" className="col-span-2 sm:col-span-1">
          {(p) => (
            <select {...p} className="field" value={filter.status} onChange={(e) => set({ status: e.target.value })}>
              <option value="">All</option>
              {Object.entries(STATUS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          )}
        </Field>
        <Field label="From">
          {(p) => <input {...p} type="date" className="field" value={filter.date_from} max={filter.date_to || undefined} onChange={(e) => set({ date_from: e.target.value })} />}
        </Field>
        <Field label="To">
          {(p) => <input {...p} type="date" className="field" value={filter.date_to} min={filter.date_from || undefined} onChange={(e) => set({ date_to: e.target.value })} />}
        </Field>
        <Button className={filtered ? '' : 'invisible hidden lg:block'} onClick={() => { setTyped(''); setParams({}, { replace: true }) }}>Clear</Button>
      </div>

      <Problem error={cases.error} />
      {!cases.data && cases.loading && <Loading what="cases" />}
      {cases.data && cases.data.total === 0 && (
        <div className="sheet px-6 py-12 text-center">
          {filtered ? (
            <p>No case matches this search.</p>
          ) : (
            <>
              <p className="font-medium">No cases yet</p>
              {isInvestigator && <p className="mt-1 text-lead">Create a case to describe a face and draw the first sketch.</p>}
            </>
          )}
        </div>
      )}
      {cases.data && cases.data.total > 0 && (
        <>
          <p className="mb-2 text-sm text-lead" role="status">{cases.data.total === 1 ? '1 case' : `${cases.data.total} cases`}</p>
          <ul className="sheet divide-y divide-rule">
            {cases.data.items.map((c) => <CaseRow key={c.case_id} item={c} showOwner={!isInvestigator} />)}
          </ul>
          <Pages page={page} size={PAGE} total={cases.data.total} onPage={(n) => set({ page: n > 1 ? String(n) : '' })} />
        </>
      )}
      {creating && <CaseForm onClose={() => setCreating(false)} onSaved={(saved) => navigate(`/cases/${saved.case_id}/describe`)} />}
    </>
  )
}

function CaseRow({ item, showOwner }: { item: Case; showOwner: boolean }) {
  return (
    <li className="relative flex gap-4 p-3 hover:bg-bench-light sm:p-4">
      <div className="h-[6.1rem] w-[5.5rem] shrink-0 overflow-hidden border border-rule bg-bench-light">
        {item.cover_sketch_id && <SketchImage sketchId={item.cover_sketch_id} version={0} thumb />}
      </div>
      <div className="grid min-w-0 grow content-center gap-x-6 gap-y-1 sm:grid-cols-[1fr_auto]">
        <div className="min-w-0">
          <p className="font-mono text-sm text-lead">{item.case_no}</p>
          <h2 className="break-words text-lg font-semibold">
            {/* The link covers the whole row */}
            <Link to={`/cases/${item.case_id}`} className="after:absolute after:inset-0">{item.title}</Link>
          </h2>
          <p className="text-sm text-lead">
            {formatDate(item.case_date)}
            {showOwner && `, ${item.owner_name}`}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-sm sm:flex-col sm:items-end sm:justify-center">
          <StatusTag status={item.status} />
          <span className="text-lead">
            {item.sketches === 0 ? 'No sketches' : item.sketches === 1 ? '1 sketch' : `${item.sketches} sketches`}
            {item.final_sketch_id && ', final chosen'}
          </span>
        </div>
      </div>
    </li>
  )
}
