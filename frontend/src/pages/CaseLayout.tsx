import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate, useParams } from 'react-router'
import { CaseForm } from '../components/CaseForm'
import { Button, Dialog, Loading, Notice, Problem, StatusTag } from '../components/ui'
import { api } from '../lib/api'
import type { CaseContext } from '../lib/case'
import { formatDate, STATUS } from '../lib/format'
import { useAction, useData, useTitle } from '../lib/hooks'
import type { Case, CaseStatus, Schema, Sketch } from '../lib/types'

const tab = ({ isActive }: { isActive: boolean }) =>
  `block whitespace-nowrap border-b-4 px-1 pb-2 pt-3 font-medium ${isActive ? 'border-marker text-ink' : 'border-transparent text-lead hover:text-ink'}`

/** Header and tabs of one case. The tabs follow the order of the work. */
export function CaseLayout() {
  const { caseId } = useParams()
  const navigate = useNavigate()
  const found = useData<Case>(`/cases/${caseId}`)
  const schema = useData<Schema>('/attribute-schema')
  const sketches = useData<Sketch[]>(`/cases/${caseId}/sketches`)
  const [dialog, setDialog] = useState<'edit' | 'delete' | null>(null)
  useTitle(found.data ? `${found.data.case_no} ${found.data.title}` : 'Case')

  const { reload: reloadCase } = found
  const { reload: reloadSketches } = sketches
  const refresh = useCallback(() => {
    reloadCase()
    reloadSketches()
  }, [reloadCase, reloadSketches])

  const status = useAction(async (value: CaseStatus) => found.setData(await api.patch<Case>(`/cases/${caseId}`, { status: value })))
  const remove = useAction(async () => {
    await api.delete(`/cases/${caseId}`)
    navigate('/cases', { replace: true })
  })

  if (found.error && !found.data)
    return (
      <div className="max-w-xl space-y-4">
        <h1>{found.status === 403 ? 'Not your case' : 'Case not available'}</h1>
        <Problem error={found.error} />
        <p><Link to="/cases" className="link">Back to the cases</Link></p>
      </div>
    )
  if (!found.data || !schema.data || !sketches.data) {
    const problem = schema.error ?? sketches.error
    return problem ? <Problem error={problem} /> : <Loading what="case" />
  }

  const item = found.data
  const context: CaseContext = { case: item, schema: schema.data, sketches: sketches.data, refresh }
  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-x-8 gap-y-3">
        <div className="min-w-0">
          <p className="font-mono text-sm text-lead">{item.case_no}</p>
          <h1 className="break-words">{item.title}</h1>
          <p className="mt-1 text-sm text-lead">{formatDate(item.case_date)}, {item.owner_name}</p>
        </div>
        {item.can_edit ? (
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-2 text-sm">
              Status
              <select className="field field-small" value={item.status} disabled={status.busy} onChange={(e) => void status.run(e.target.value as CaseStatus)}>
                {Object.entries(STATUS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <Button small onClick={() => setDialog('edit')}>Edit details</Button>
            <Button small look="danger" onClick={() => setDialog('delete')}>Delete</Button>
          </div>
        ) : (
          <StatusTag status={item.status} />
        )}
      </header>
      <Problem error={status.error} />
      {!item.can_edit && <div className="mt-4"><Notice kind="plain">You can look at this case but not change it.</Notice></div>}

      <Tabs item={item} />

      <Outlet context={context} />

      {dialog === 'edit' && (
        <CaseForm existing={item} onClose={() => setDialog(null)} onSaved={(saved) => { found.setData(saved); setDialog(null) }} />
      )}
      {dialog === 'delete' && (
        <Dialog title="Delete this case?" onClose={() => setDialog(null)}>
          <p>
            {item.case_no}, {item.title}, will disappear from your list together with its sketches and reports. Only someone with
            access to the database can bring it back.
          </p>
          <div className="mt-5 flex gap-3">
            <Button look="danger" busy={remove.busy} onClick={() => void remove.run()}>Delete case</Button>
            <Button onClick={() => setDialog(null)}>Keep case</Button>
          </div>
          <div className="mt-4"><Problem error={remove.error} /></div>
        </Dialog>
      )}
    </>
  )
}

function Tabs({ item }: { item: Case }) {
  const { pathname } = useLocation()
  const bar = useRef<HTMLElement>(null)
  // On a phone the tabs do not fit side by side: keep the open one in view
  useEffect(() => {
    const open = bar.current?.querySelector<HTMLElement>('[aria-current="page"]')
    if (open) bar.current?.scrollTo({ left: open.offsetLeft - 24 })
  }, [pathname])
  return (
    <nav ref={bar} aria-label="Case" className="scroll-x relative -mx-4 mb-6 mt-3 border-b border-rule px-4 sm:mx-0 sm:px-0">
      <ul className="flex gap-6">
        <li><NavLink end to="." className={tab}>History</NavLink></li>
        {item.can_edit && <li><NavLink to="describe" className={tab}>Description</NavLink></li>}
        <li><NavLink to="attributes" className={tab}>Attributes</NavLink></li>
        <li><NavLink to="sketches" className={tab}>Sketches{item.sketches > 0 && ` (${item.sketches})`}</NavLink></li>
        <li><NavLink to="compare" className={tab}>Compare</NavLink></li>
        <li><NavLink to="report" className={tab}>Report</NavLink></li>
      </ul>
    </nav>
  )
}
