import { Link, Navigate, Outlet, Route, Routes, useLocation } from 'react-router'
import { Shell } from './components/Shell'
import { Loading } from './components/ui'
import { useAuth, useUser } from './lib/auth'
import { useTitle } from './lib/hooks'
import { Account } from './pages/Account'
import { AdminLayout } from './pages/admin/AdminLayout'
import { AuditLog } from './pages/admin/AuditLog'
import { ModelSettingsPage } from './pages/admin/ModelSettings'
import { Users } from './pages/admin/Users'
import { AttributeReview } from './pages/AttributeReview'
import { CaseHistory } from './pages/CaseHistory'
import { CaseLayout } from './pages/CaseLayout'
import { Cases } from './pages/Cases'
import { Compare } from './pages/Compare'
import { Describe } from './pages/Describe'
import { Refine } from './pages/Refine'
import { ReportPage } from './pages/Report'
import { SignIn } from './pages/SignIn'
import { Sketches } from './pages/Sketches'

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<SignIn />} />
      <Route element={<SignedIn />}>
        <Route element={<Shell />}>
          <Route index element={<Home />} />
          <Route path="account" element={<Account />} />
          <Route path="cases" element={<Cases />} />
          <Route path="cases/:caseId" element={<CaseLayout />}>
            <Route index element={<CaseHistory />} />
            <Route path="describe" element={<Describe />} />
            <Route path="attributes/:attributeId?" element={<AttributeReview />} />
            <Route path="sketches" element={<Sketches />} />
            <Route path="sketches/:sketchId" element={<Refine />} />
            <Route path="compare" element={<Compare />} />
            <Route path="report" element={<ReportPage />} />
          </Route>
          <Route path="admin" element={<AdminLayout />}>
            <Route index element={<Users />} />
            <Route path="audit" element={<AuditLog />} />
            <Route path="settings" element={<ModelSettingsPage />} />
          </Route>
          <Route path="*" element={<NotFound />} />
        </Route>
      </Route>
    </Routes>
  )
}

/** Everything behind the sign-in. A temporary password must be replaced first. */
function SignedIn() {
  const { user, previousId, checking } = useAuth()
  const location = useLocation()
  if (checking) return <div className="mx-auto max-w-page px-6"><Loading what="your account" /></div>
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search, previousId }} />
  if (user.must_change_password && location.pathname !== '/account') return <Navigate to="/account" replace />
  return <Outlet />
}

/** Investigators start at their cases, administrators at the accounts (FR-AUTH-01). */
function Home() {
  const user = useUser()
  return <Navigate to={user.role === 'admin' ? '/admin' : '/cases'} replace />
}

function NotFound() {
  useTitle('Page not found')
  return (
    <>
      <h1>Page not found</h1>
      <p className="mt-2">
        This address does not exist. <Link to="/" className="link">Go to the start page</Link>
      </p>
    </>
  )
}
