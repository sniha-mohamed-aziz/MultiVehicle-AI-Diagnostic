import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Check, UserPlus } from 'lucide-react'
import { AuthCard } from '@/components/auth/AuthShell'
import { useAuth } from '@/components/auth/AuthProvider'
import { Field, FormError } from '@/components/auth/Field'
import { Button } from '@/components/ui'
import { checkPassword } from '@/lib/authClient'

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export default function SignUp() {
  const { register } = useAuth()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [pw, setPw] = useState('')
  const [pw2, setPw2] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [touched, setTouched] = useState(false)
  const check = checkPassword(pw)

  const errors = {
    name: name.trim().length < 2 ? 'Enter your full name.' : null,
    email: !EMAIL.test(email.trim()) ? 'Enter a valid e-mail address.' : null,
    pw: !check.ok ? 'Password does not meet the rules below.' : null,
    pw2: pw !== pw2 ? 'Passwords do not match.' : null,
  }
  const valid = !Object.values(errors).some(Boolean)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setTouched(true)
    if (!valid) return
    setBusy(true); setError(null)
    try { await register(email, pw, name.trim().replace(/\s+/g, ' ')) } catch (err) { setError((err as Error).message); setBusy(false) }
  }

  return (
    <AuthCard title="Create your account" subtitle="New accounts are reviewed by an administrator before they can be used."
      footer={<>Already registered? <Link to="/login" className="text-volt-300 hover:text-volt-400">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Field label="Full name" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} error={touched ? errors.name : null} maxLength={80} />
        <Field label="E-mail" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} error={touched ? errors.email : null} />
        <Field label="Password" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} error={touched ? errors.pw : null}
          hint={<ul className="space-y-0.5">{check.rules.map((r) => <li key={r.label} className={`flex items-center gap-1.5 ${r.ok ? 'text-ok' : ''}`}><Check size={11} className={r.ok ? '' : 'opacity-30'} />{r.label}</li>)}</ul>} />
        <Field label="Confirm password" type="password" autoComplete="new-password" value={pw2} onChange={(e) => setPw2(e.target.value)} error={touched ? errors.pw2 : null} />
        <FormError message={error} />
        <Button type="submit" className="w-full" disabled={busy}><UserPlus size={16} />{busy ? 'Creating account…' : 'Create account'}</Button>
      </form>
    </AuthCard>
  )
}
