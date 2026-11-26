import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { LogIn } from 'lucide-react'
import { AuthCard } from '@/components/auth/AuthShell'
import { useAuth } from '@/components/auth/AuthProvider'
import { Field, FormError } from '@/components/auth/Field'
import { Button } from '@/components/ui'

export default function Login() {
  const { signIn } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!email.trim() || !password) { setError('Enter your e-mail and password.'); return }
    setBusy(true); setError(null)
    try { await signIn(email, password, remember) } catch (err) { setError((err as Error).message); setBusy(false) }
    // on success the guard redirects; the component unmounts
  }

  return (
    <AuthCard title="Sign in" subtitle="Access your diagnostics, vehicles and reports."
      footer={<>No account yet? <Link to="/signup" className="text-volt-300 hover:text-volt-400">Create one</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Field label="E-mail" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
        <Field label="Password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        <div className="flex items-center justify-between text-sm">
          <label className="flex items-center gap-2 text-steel-200"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />Keep me signed in</label>
          <Link to="/forgot-password" className="text-volt-300 hover:text-volt-400">Forgot password?</Link>
        </div>
        <FormError message={error} />
        <Button type="submit" className="w-full" disabled={busy}><LogIn size={16} />{busy ? 'Signing in…' : 'Sign in'}</Button>
      </form>
    </AuthCard>
  )
}
