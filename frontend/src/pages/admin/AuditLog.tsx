import { useState } from 'react'
import { Button, Field, Loading, Pages, Problem } from '../../components/ui'
import { query } from '../../lib/api'
import { formatTime } from '../../lib/format'
import { useData, useDebounced, useTitle } from '../../lib/hooks'
import type { AuditEntry, User } from '../../lib/types'

const PAGE = 50
const NONE = { search: '', action: '', user_id: '', date_from: '', date_to: '' }

/** Who did what and when (FR-ADM-02). Entries cannot be changed or deleted. */
export function AuditLog() {
  useTitle('Audit log')
  const [filter, setFilter] = useState(NONE)
  const [page, setPage] = useState(1)
  const actions = useData<Record<string, string>>('/admin/audit/actions')
  const users = useData<User[]>('/admin/users')
  const late = useDebounced(filter, 250)
  const log = useData<{ items: AuditEntry[]; total: number }>(`/admin/audit${query({ ...late, page, page_size: PAGE })}`)
  const set = (key: keyof typeof NONE) => (event: { target: { value: string } }) => {
    setFilter((old) => ({ ...old, [key]: event.target.value }))
    setPage(1)
  }

  return (
    <>
      <div role="search" className="sheet mb-5 grid grid-cols-2 gap-4 p-4 lg:grid-cols-[1fr_12rem_12rem_9.5rem_9.5rem_auto] lg:items-end">
        <Field label="Case, name or detail" className="col-span-2 lg:col-span-1">{(p) => <input {...p} type="search" className="field" value={filter.search} onChange={set('search')} />}</Field>
        <Field label="Action">
          {(p) => (
            <select {...p} className="field" value={filter.action} onChange={set('action')}>
              <option value="">All</option>
              {Object.entries(actions.data ?? {}).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          )}
        </Field>
        <Field label="Person">
          {(p) => (
            <select {...p} className="field" value={filter.user_id} onChange={set('user_id')}>
              <option value="">Everyone</option>
              {users.data?.map((u) => <option key={u.user_id} value={u.user_id}>{u.name}</option>)}
            </select>
          )}
        </Field>
        <Field label="From">{(p) => <input {...p} type="date" className="field" value={filter.date_from} onChange={set('date_from')} />}</Field>
        <Field label="To">{(p) => <input {...p} type="date" className="field" value={filter.date_to} onChange={set('date_to')} />}</Field>
        <Button className={Object.values(filter).some(Boolean) ? '' : 'invisible hidden lg:block'} onClick={() => { setFilter(NONE); setPage(1) }}>Clear</Button>
      </div>
      <Problem error={log.error} />
      {!log.data && log.loading && <Loading what="log" />}
      {log.data && (
        <>
          <p className="mb-2 text-sm text-lead" role="status">{log.data.total === 1 ? '1 entry' : `${log.data.total} entries`}</p>
          {log.data.total > 0 && (
            <div className="sheet scroll-x">
              <table className="table-plain min-w-[52rem]">
                <thead>
                  <tr>
                    <th scope="col" className="w-44">Time</th>
                    <th scope="col">Person</th>
                    <th scope="col">Action</th>
                    <th scope="col">Where</th>
                    <th scope="col">Detail</th>
                  </tr>
                </thead>
                <tbody>
                  {log.data.items.map((e) => (
                    <tr key={e.log_id}>
                      <td className="whitespace-nowrap">{formatTime(e.time)}</td>
                      <td>{e.user_name || e.user_email || 'Unknown'}</td>
                      <td>{e.action_label}</td>
                      <td className="break-words">{e.target}</td>
                      <td className="max-w-[22rem] break-words">{e.details}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pages page={page} size={PAGE} total={log.data.total} onPage={setPage} />
        </>
      )}
    </>
  )
}
