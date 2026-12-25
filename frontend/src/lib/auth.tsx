import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, forgetImages, token, whenSignedOut } from './api'
import type { Session, User } from './types'

interface Auth {
  user: User | null
  /** Who was signed in before, so that the next person does not land on their page. */
  previousId: number | null
  /** True while a stored login is being checked after a page reload. */
  checking: boolean
  /** Why the user was signed out, if it was not their own choice. */
  notice: string | null
  start: (session: Session) => void
  signOut: () => void
}

const AuthContext = createContext<Auth | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [{ user, previousId }, setWho] = useState<Pick<Auth, 'user' | 'previousId'>>({ user: null, previousId: null })
  const [checking, setChecking] = useState(() => token.get() !== null)
  const [notice, setNotice] = useState<string | null>(null)

  const end = useCallback((message: string | null) => {
    token.clear()
    forgetImages()
    setWho((old) => ({ user: null, previousId: old.user?.user_id ?? old.previousId }))
    setNotice(message)
  }, [])

  useEffect(() => {
    whenSignedOut(end)
    if (token.get() === null) return
    api
      .get<User>('/auth/me')
      .then((me) => setWho({ user: me, previousId: null }), () => {})
      .finally(() => setChecking(false))
  }, [end])

  const value = useMemo<Auth>(
    () => ({
      user,
      previousId,
      checking,
      notice,
      start: (session) => {
        token.set(session.access_token)
        setNotice(null)
        setWho({ user: session.user, previousId: null })
      },
      signOut: () => end(null),
    }),
    [user, previousId, checking, notice, end],
  )
  return <AuthContext value={value}>{children}</AuthContext>
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('useAuth needs an AuthProvider')
  return auth
}

/** The signed-in user. Only for screens behind the sign-in. */
export function useUser(): User {
  const { user } = useAuth()
  if (!user) throw new Error('Nobody is signed in')
  return user
}
