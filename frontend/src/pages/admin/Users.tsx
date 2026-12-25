import { useState, type FormEvent } from 'react'
import { Button, Dialog, Field, Loading, Notice, Problem } from '../../components/ui'
import { api } from '../../lib/api'
import { formatTime } from '../../lib/format'
import { useAction, useData, useTitle } from '../../lib/hooks'
import type { User } from '../../lib/types'

interface NewPassword {
  user: User
  temporary_password: string
}

/** Accounts are only made here. There is no public sign-up (FR-AUTH-03, FR-ADM-01). */
export function Users() {
  useTitle('Investigators')
  const users = useData<User[]>('/admin/users')
  const [creating, setCreating] = useState(false)
  const [password, setPassword] = useState<NewPassword | null>(null)

  if (users.error) return <Problem error={users.error} />
  if (!users.data) return <Loading what="accounts" />
  const show = (result: NewPassword) => {
    setCreating(false)
    setPassword(result)
    users.reload()
  }
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-lead">Every account is created here. Nobody can sign up on their own.</p>
        <Button look="main" onClick={() => setCreating(true)}>New investigator</Button>
      </div>
      <div className="sheet scroll-x">
        <table className="table-plain min-w-[44rem]">
          <thead>
            <tr>
              <th scope="col">Name</th>
              <th scope="col">Email</th>
              <th scope="col">Last sign-in</th>
              <th scope="col">State</th>
              <th scope="col"><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {users.data.map((u) => <UserRow key={u.user_id} user={u} onChanged={users.reload} onPassword={show} />)}
          </tbody>
        </table>
      </div>
      {creating && <CreateUser onClose={() => setCreating(false)} onCreated={show} />}
      {password && <ShowPassword result={password} onClose={() => setPassword(null)} />}
    </>
  )
}

function UserRow({ user, onChanged, onPassword }: { user: User; onChanged: () => void; onPassword: (p: NewPassword) => void }) {
  const [confirming, setConfirming] = useState<'deactivate' | 'reset' | null>(null)
  const act = useAction(async (what: 'activate' | 'deactivate' | 'reset-password') => {
    const result = await api.post<User | NewPassword>(`/admin/users/${user.user_id}/${what}`)
    setConfirming(null)
    if ('temporary_password' in result) onPassword(result)
    else onChanged()
  })
  const state = !user.is_active ? 'Deactivated' : user.must_change_password ? 'Waiting for first sign-in' : 'Active'
  return (
    <tr className={user.is_active ? '' : 'text-lead'}>
      <td className="font-medium">{user.name}</td>
      <td>{user.email}</td>
      <td>{user.last_login_at ? formatTime(user.last_login_at) : 'Never'}</td>
      <td>{user.role === 'admin' ? 'Administrator' : state}</td>
      <td>
        {user.role === 'investigator' && (
          <div className="flex justify-end gap-2">
            {user.is_active && <Button small onClick={() => setConfirming('reset')}>Reset password</Button>}
            {user.is_active ? (
              <Button small look="danger" onClick={() => setConfirming('deactivate')}>Deactivate</Button>
            ) : (
              <Button small busy={act.busy} onClick={() => void act.run('activate')}>Activate</Button>
            )}
          </div>
        )}
        {!confirming && <Problem error={act.error} />}
        {confirming && (
          <Dialog title={confirming === 'reset' ? `Reset the password of ${user.name}?` : `Deactivate ${user.name}?`} onClose={() => setConfirming(null)}>
            <p>
              {confirming === 'reset'
                ? 'The old password stops working at once. You get a temporary one to hand over, which must be changed at the next sign-in.'
                : 'This person is signed out and cannot sign in any more. Cases, sketches and log entries stay. You can activate the account again.'}
            </p>
            <div className="mt-5 flex gap-3">
              <Button look={confirming === 'reset' ? 'main' : 'danger'} busy={act.busy} onClick={() => void act.run(confirming === 'reset' ? 'reset-password' : 'deactivate')}>
                {confirming === 'reset' ? 'Reset password' : 'Deactivate'}
              </Button>
              <Button onClick={() => setConfirming(null)}>Cancel</Button>
            </div>
            <div className="mt-4"><Problem error={act.error} /></div>
          </Dialog>
        )}
      </td>
    </tr>
  )
}

function CreateUser({ onClose, onCreated }: { onClose: () => void; onCreated: (p: NewPassword) => void }) {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const create = useAction(async () => onCreated(await api.post<NewPassword>('/admin/users', { name, email })))
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void create.run()
  }
  return (
    <Dialog title="New investigator" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Problem error={create.error} />
        <Field label="Name">{(p) => <input {...p} required minLength={2} maxLength={120} className="field" value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <Field label="Email" hint="Used to sign in. No email is sent.">{(p) => <input {...p} type="email" required className="field" value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
        <Button type="submit" look="main" busy={create.busy}>Create account</Button>
      </form>
    </Dialog>
  )
}

function ShowPassword({ result, onClose }: { result: NewPassword; onClose: () => void }) {
  const [copied, setCopied] = useState(false)
  return (
    <Dialog title={`Temporary password for ${result.user.name}`} onClose={onClose}>
      <p>Write it down or copy it now. It is shown only once and must be changed at the first sign-in.</p>
      <p className="my-4 select-all break-all border border-ink bg-marker-pale px-4 py-3 text-center font-mono text-xl font-semibold">{result.temporary_password}</p>
      <div className="flex flex-wrap items-center gap-3">
        {/* Copying needs https or localhost, so the button is only there when it works */}
        {'clipboard' in navigator && window.isSecureContext && (
          <Button onClick={() => void navigator.clipboard.writeText(result.temporary_password).then(() => setCopied(true))}>Copy password</Button>
        )}
        <Button look="main" onClick={onClose}>Done</Button>
        {copied && <Notice kind="good">Copied</Notice>}
      </div>
    </Dialog>
  )
}
