import { NavLink, Outlet } from 'react-router'
import { Notice } from '../../components/ui'
import { useUser } from '../../lib/auth'
import { useTitle } from '../../lib/hooks'

const tab = ({ isActive }: { isActive: boolean }) =>
  `block whitespace-nowrap border-b-4 px-1 pb-2 pt-3 font-medium ${isActive ? 'border-marker text-ink' : 'border-transparent text-lead hover:text-ink'}`

export function AdminLayout() {
  const user = useUser()
  if (user.role !== 'admin') return <NotAllowed />
  return (
    <>
      <h1>Administration</h1>
      <nav aria-label="Administration" className="scroll-x mb-6 border-b border-rule">
        <ul className="flex gap-6">
          <li><NavLink end to="/admin" className={tab}>Investigators</NavLink></li>
          <li><NavLink to="/admin/audit" className={tab}>Audit log</NavLink></li>
          <li><NavLink to="/admin/settings" className={tab}>Image model</NavLink></li>
        </ul>
      </nav>
      <Outlet />
    </>
  )
}

function NotAllowed() {
  useTitle('Not allowed')
  return <Notice kind="alert">This page is only for administrators.</Notice>
}
