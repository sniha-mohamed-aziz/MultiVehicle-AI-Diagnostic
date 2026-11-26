import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { MailCheck, Send } from 'lucide-react'
import { AuthCard } from '@/components/auth/AuthShell'
import { useAuth } from '@/components/auth/AuthProvider'
import { Field, FormError } from '@/components/auth/Field'
import { Button } from '@/components/ui'

export default function ForgotPassword() {
  const { resetPassword } = useAuth()
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) { setError('Enter a valid e-mail address.'); return }
    setBusy(true); setError(null)
    try { await resetPassword(email); setSent(true) } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }

  return (
    <AuthCard title="Reset your password" subtitle="We will e-mail you a link to choose a new password."
      footer={<Link to="/login" className="text-volt-300 hover:text-volt-400">Back to sign in</Link>}>
      {sent ? (
        <div role="status" className="flex items-start gap-3 rounded-xl border border-ok/30 bg-ok/10 p-4 text-sm text-steel-100">
          <MailCheck className="mt-0.5 shrink-0 text-ok" size={18} />
          <p>If an account exists for <b>{email.trim()}</b>, a reset link is on its way. Check your inbox and spam folder.</p>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4" noValidate>
          <Field label="E-mail" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
          <FormError message={error} />
          <Button type="submit" className="w-full" disabled={busy}><Send size={16} />{busy ? 'Sending…' : 'Send reset link'}</Button>
        </form>
      )}
    </AuthCard>
  )
}
