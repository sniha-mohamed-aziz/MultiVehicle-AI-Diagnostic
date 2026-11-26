import type { ReactNode } from 'react'
import { motion } from 'framer-motion'
import { AlertTriangle, Clock, Loader2, LogOut, RefreshCw, ShieldAlert, Wrench } from 'lucide-react'
import { Logo } from '@/components/layout/AppShell'
import { Button } from '@/components/ui'
import { useReducedMotion } from '@/hooks/common'
import { useState } from 'react'
import { useAuth } from './AuthProvider'

/** Centered glass card on the same charcoal / electric-blue backdrop as the app. */
export function AuthCard({ title, subtitle, children, footer }: { title: string; subtitle?: string; children: ReactNode; footer?: ReactNode }) {
  const reduced = useReducedMotion()
  return (
    <div className="relative flex min-h-dvh flex-col items-center justify-center overflow-hidden px-4 py-10">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_50%_-10%,rgba(45,140,255,0.18),transparent_60%)]" />
      <motion.div initial={reduced ? false : { opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
        className="relative w-full max-w-md">
        <div className="mb-8 flex justify-center"><Logo /></div>
        <div className="surface p-6 md:p-8">
          <h1 className="title-xl text-2xl text-white">{title}</h1>
          {subtitle && <p className="mt-1.5 text-sm text-steel-300">{subtitle}</p>}
          <div className="mt-6">{children}</div>
        </div>
        {footer && <div className="mt-5 text-center text-sm text-steel-300">{footer}</div>}
      </motion.div>
    </div>
  )
}

export function FullScreenLoader({ label = 'Loading your workspace' }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" className="flex min-h-dvh items-center justify-center">
      <div className="flex items-center gap-3 text-steel-300"><Loader2 className="animate-spin text-volt-400" size={18} /><span className="eyebrow">{label}</span></div>
    </div>
  )
}

export function ConfigMissing({ missing }: { missing: string[] }) {
  return (
    <AuthCard title="Firebase is not configured" subtitle="The app is set to Firebase authentication, but the web configuration is incomplete.">
      <div className="flex items-start gap-3 rounded-xl border border-warn/40 bg-warn/10 p-4 text-sm text-steel-100">
        <AlertTriangle className="mt-0.5 shrink-0 text-warn" size={18} />
        <div>
          <p className="font-semibold text-warn">Missing in frontend/.env</p>
          <ul className="mt-2 list-disc pl-5 font-mono text-xs text-steel-200">{missing.map((m) => <li key={m}>{m}</li>)}</ul>
          <p className="mt-3 text-steel-300">Follow <b>docs/FIREBASE_SETUP.md</b>, then restart the dev server. No Firebase project is connected until you provide these values.</p>
        </div>
      </div>
    </AuthCard>
  )
}

export function PendingScreen() {
  const { profile, refresh, signOut, error } = useAuth()
  const [busy, setBusy] = useState(false)
  const check = async () => { setBusy(true); try { await refresh() } catch { /* error is shown from context */ } finally { setBusy(false) } }
  return (
    <AuthCard title="Awaiting approval" subtitle={profile?.email ? `Signed in as ${profile.email}` : undefined}>
      <div className="flex items-start gap-3 rounded-xl border border-volt-400/30 bg-volt-500/10 p-4 text-sm text-steel-100">
        <Clock className="mt-0.5 shrink-0 text-volt-300" size={18} />
        <p>Your account has been created. An administrator must approve it before you can access diagnostics, vehicles and reports.</p>
      </div>
      {error && <p role="alert" className="mt-3 text-sm text-crit">{error}</p>}
      <div className="mt-5 flex flex-wrap gap-3">
        <Button onClick={check} disabled={busy}><RefreshCw size={14} className={busy ? 'animate-spin' : ''} />Check again</Button>
        <Button variant="ghost" onClick={() => void signOut()}><LogOut size={14} />Sign out</Button>
      </div>
    </AuthCard>
  )
}

export function DisabledScreen() {
  const { signOut } = useAuth()
  return (
    <AuthCard title="Account disabled">
      <div className="flex items-start gap-3 rounded-xl border border-crit/40 bg-crit/10 p-4 text-sm text-steel-100">
        <ShieldAlert className="mt-0.5 shrink-0 text-crit" size={18} /><p>This account has been disabled. Please contact an administrator.</p>
      </div>
      <Button variant="ghost" className="mt-5" onClick={() => void signOut()}><LogOut size={14} />Sign out</Button>
    </AuthCard>
  )
}

export function AuthErrorScreen() {
  const { error, signOut } = useAuth()
  return (
    <AuthCard title="Cannot reach the server" subtitle="Your sign-in is fine, but the AutoDiag API did not answer.">
      <p role="alert" className="text-sm text-steel-200">{error}</p>
      <div className="mt-5 flex gap-3">
        <Button onClick={() => window.location.reload()}><RefreshCw size={14} />Retry</Button>
        <Button variant="ghost" onClick={() => void signOut()}><LogOut size={14} />Sign out</Button>
      </div>
    </AuthCard>
  )
}

export function Forbidden() {
  return (
    <div className="mx-auto mt-16 max-w-md text-center">
      <Wrench className="mx-auto text-steel-400" size={28} />
      <h1 className="title-xl mt-3 text-2xl text-white">Administrators only</h1>
      <p className="mt-2 text-sm text-steel-300">Your role does not allow access to this page.</p>
    </div>
  )
}
