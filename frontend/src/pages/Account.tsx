import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { Button, Field, Notice, Problem } from '../components/ui'
import { api, ApiError } from '../lib/api'
import { useAuth, useUser } from '../lib/auth'
import { useAction, useTitle } from '../lib/hooks'
import type { Session } from '../lib/types'

export function Account() {
  useTitle('Your account')
  const user = useUser()
  const { start } = useAuth()
  const navigate = useNavigate()
  const forced = user.must_change_password
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [again, setAgain] = useState('')
  const [saved, setSaved] = useState(false)

  const change = useAction(async () => {
    setSaved(false)
    if (next !== again) throw new ApiError(0, 'The two new passwords are not the same.')
    start(await api.post<Session>('/auth/change-password', { current_password: current, new_password: next }))
    setCurrent('')
    setNext('')
    setAgain('')
    setSaved(true)
    if (forced) navigate('/', { replace: true })
  })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void change.run()
  }

  return (
    <div className="max-w-lg">
      <h1>{forced ? 'Choose your own password' : 'Your account'}</h1>
      <p className="mb-6 mt-1 text-lead">
        {user.name}, {user.email}, {user.role === 'admin' ? 'administrator' : 'investigator'}
      </p>
      <form onSubmit={submit} className="sheet space-y-5 p-6">
        {forced ? (
          <Notice kind="plain">You signed in with a temporary password. Replace it to continue.</Notice>
        ) : (
          <h2>Change password</h2>
        )}
        <Problem error={change.error} />
        {saved && <Notice kind="good">Your password is changed.</Notice>}
        <Field label={forced ? 'Temporary password' : 'Current password'}>
          {(p) => <input {...p} type="password" required autoComplete="current-password" className="field" value={current} onChange={(e) => setCurrent(e.target.value)} />}
        </Field>
        <Field label="New password" hint="At least 8 characters, with letters and digits.">
          {(p) => <input {...p} type="password" required minLength={8} autoComplete="new-password" className="field" value={next} onChange={(e) => setNext(e.target.value)} />}
        </Field>
        <Field label="New password again">
          {(p) => <input {...p} type="password" required autoComplete="new-password" className="field" value={again} onChange={(e) => setAgain(e.target.value)} />}
        </Field>
        <Button type="submit" look="main" busy={change.busy}>Change password</Button>
      </form>
    </div>
  )
}
