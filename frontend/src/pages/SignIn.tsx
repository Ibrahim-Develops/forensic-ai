import { useState, type FormEvent } from 'react'
import { Navigate, useLocation } from 'react-router'
import { DrawingFace } from '../components/FaceMap'
import face from '../components/signin-face.json'
import { Button, Field, Notice, Problem } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useAction, useTitle } from '../lib/hooks'
import type { OutlineLine, Session } from '../lib/types'

export function SignIn() {
  useTitle('Sign in')
  const { user, notice, start } = useAuth()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const signIn = useAction(async () => start(await api.post<Session>('/auth/login', { email, password })))

  if (user) {
    // Back to the page that asked for the sign-in, unless it was someone else's
    const { from, previousId } = (location.state ?? {}) as { from?: string; previousId?: number | null }
    const samePerson = previousId == null || previousId === user.user_id
    return <Navigate to={from && samePerson ? from : '/'} replace />
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    void signIn.run()
  }
  return (
    <main className="grid min-h-screen lg:grid-cols-[1fr_minmax(26rem,34rem)]">
      <div className="hidden items-end justify-center overflow-hidden bg-bench lg:flex">
        <DrawingFace lines={face as unknown as OutlineLine[]} className="h-[min(88vh,60vw)] w-auto text-ink" />
      </div>
      <div className="flex flex-col justify-center bg-sheet px-6 py-10 sm:px-14">
        <div className="mx-auto w-full max-w-sm">
          <img src="/icon.svg" alt="" className="mb-4 h-11 w-11" />
          <h1 className="text-3xl" style={{ fontStretch: '120%' }}>Forensic AI</h1>
          <p className="mb-8 mt-2 text-lead">Facial sketches from a witness description</p>

          <form onSubmit={submit} className="space-y-5">
            {notice && !signIn.error && <Notice kind="warn">{notice}</Notice>}
            <Problem error={signIn.error} />
            <Field label="Email">
              {(p) => (
                <input {...p} type="email" required autoComplete="username" autoFocus className="field" value={email} onChange={(e) => setEmail(e.target.value)} />
              )}
            </Field>
            <Field label="Password">
              {(p) => (
                <input {...p} type="password" required autoComplete="current-password" className="field" value={password} onChange={(e) => setPassword(e.target.value)} />
              )}
            </Field>
            <Button type="submit" look="main" busy={signIn.busy} className="w-full">Sign in</Button>
          </form>

          <p className="mt-6 text-sm text-lead">No account, or password forgotten? Ask your administrator.</p>
          <p className="mt-8 border-t border-rule pt-4 text-sm text-lead">
            For investigative support only. A sketch is not proof of identity.
          </p>
        </div>
      </div>
    </main>
  )
}
