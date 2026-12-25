import { Link, NavLink, Outlet } from 'react-router'
import { useAuth, useUser } from '../lib/auth'

const entry = ({ isActive }: { isActive: boolean }) =>
  `flex h-full items-center border-b-4 px-1 pt-1 font-medium ${isActive ? 'border-marker text-sheet' : 'border-transparent text-bench hover:text-sheet'}`

/** The bar on top of every screen after sign-in. */
export function Shell() {
  const user = useUser()
  const { signOut } = useAuth()
  return (
    <>
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:bg-marker focus:px-4 focus:py-2 focus:text-ink">
        Skip to the content
      </a>
      <header className="bg-ink text-sheet">
        <div className="mx-auto flex max-w-page flex-wrap items-center gap-x-4 px-4 sm:gap-x-8 sm:px-6">
          <Link to="/" className="flex h-14 items-center gap-2.5 text-lg font-bold" style={{ fontStretch: '118%' }}>
            <img src="/icon.svg" alt="" className="h-7 w-7" />
            Forensic AI
          </Link>
          {/* Nothing else is open until a temporary password is replaced */}
          {!user.must_change_password && (
            <nav aria-label="Main" className="order-3 flex h-12 min-w-[50%] items-stretch gap-6 sm:order-none sm:h-14 sm:min-w-0">
              <NavLink to="/cases" className={entry}>
                Cases
              </NavLink>
              {user.role === 'admin' && (
                <NavLink to="/admin" className={entry}>
                  Administration
                </NavLink>
              )}
            </nav>
          )}
          {/* On a phone the name moves to the second row, next to the menu */}
          <div className="contents text-sm sm:ml-auto sm:flex sm:items-center sm:gap-4 sm:py-2">
            <Link to="/account" className="order-4 ml-auto max-w-[45%] truncate text-bench hover:text-sheet hover:underline sm:order-none sm:ml-0 sm:max-w-none">
              {user.name}
            </Link>
            <button type="button" onClick={signOut} className="order-2 ml-auto rounded border border-lead px-3 py-1.5 font-medium hover:border-sheet sm:order-none sm:ml-0">
              Sign out
            </button>
          </div>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-page px-4 pb-16 pt-6 sm:px-6">
        <Outlet />
      </main>
    </>
  )
}
