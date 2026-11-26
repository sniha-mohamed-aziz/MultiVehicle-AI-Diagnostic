import { useState, type FormEvent } from 'react'
import { KeyRound, LogOut, Save } from 'lucide-react'
import { Card, PageHeader, Button } from '@/components/ui'
import { useAuth } from '@/components/auth/AuthProvider'
import { Field, FormError } from '@/components/auth/Field'
import { RoleBadge, StatusBadge } from '@/components/auth/badges'

export default function Profile() {
  const { profile, mode, updateName, resetPassword, signOut } = useAuth()
  const [name, setName] = useState(profile?.display_name ?? '')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  if (!profile) return null
  const dev = mode === 'apikey'

  const save = async (e: FormEvent) => {
    e.preventDefault()
    const clean = name.trim().replace(/\s+/g, ' ')
    if (clean.length < 2) { setMsg({ ok: false, text: 'Name must have at least 2 characters.' }); return }
    setBusy(true); setMsg(null)
    try { await updateName(clean); setMsg({ ok: true, text: 'Profile updated.' }) } catch (err) { setMsg({ ok: false, text: (err as Error).message }) } finally { setBusy(false) }
  }
  const reset = async () => {
    if (!profile.email) return
    setMsg(null)
    try { await resetPassword(profile.email); setMsg({ ok: true, text: `Password reset link sent to ${profile.email}.` }) } catch (err) { setMsg({ ok: false, text: (err as Error).message }) }
  }

  return (
    <div className="max-w-2xl space-y-5">
      <PageHeader eyebrow="Account" title="Profile" />
      <Card>
        <dl className="grid grid-cols-[8rem_1fr] items-center gap-y-3 text-sm">
          <dt className="text-steel-400">E-mail</dt><dd className="text-white">{profile.email ?? '—'}</dd>
          <dt className="text-steel-400">Role</dt><dd><RoleBadge role={profile.role} /></dd>
          <dt className="text-steel-400">Status</dt><dd><StatusBadge status={profile.status} /></dd>
        </dl>
        {dev && <p className="mt-4 text-xs text-warn">Development mode (API key): profiles, roles and sign-in are available only with Firebase authentication.</p>}
      </Card>
      {!dev && (
        <>
          <Card>
            <form onSubmit={save} className="space-y-4" noValidate>
              <Field label="Display name" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} autoComplete="name" />
              <FormError message={msg && !msg.ok ? msg.text : null} />
              {msg?.ok && <p role="status" className="text-sm text-ok">{msg.text}</p>}
              <Button type="submit" disabled={busy}><Save size={16} />{busy ? 'Saving…' : 'Save changes'}</Button>
            </form>
          </Card>
          <Card>
            <p className="font-semibold text-white">Password</p>
            <p className="mb-3 mt-1 text-sm text-steel-400">We send a secure reset link to your e-mail address.</p>
            <Button variant="ghost" onClick={reset}><KeyRound size={16} />Send password reset e-mail</Button>
          </Card>
          <Button variant="ghost" onClick={() => void signOut()}><LogOut size={16} />Sign out</Button>
        </>
      )}
    </div>
  )
}
