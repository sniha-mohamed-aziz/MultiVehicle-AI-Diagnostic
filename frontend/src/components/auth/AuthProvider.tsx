import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, ApiError, setAuthHooks } from '@/services/api'
import { friendlyAuthError, type AuthClient, type AuthIdentity } from '@/lib/authClient'
import { AUTH_MODE, createFirebaseAuthClient, missingFirebaseConfig } from '@/lib/firebase'
import { useApp } from '@/store/app'
import type { Me } from '@/types/api'

export type AuthPhase = 'loading' | 'signed_out' | 'pending' | 'active' | 'disabled' | 'error' | 'misconfigured'

export interface AuthState {
  mode: 'firebase' | 'apikey'
  phase: AuthPhase
  profile: Me | null
  identity: AuthIdentity | null
  error: string | null
  missingConfig: string[]
  isAdmin: boolean
  signIn: (email: string, password: string, remember: boolean) => Promise<void>
  register: (email: string, password: string, displayName: string) => Promise<void>
  signOut: () => Promise<void>
  resetPassword: (email: string) => Promise<void>
  /** Re-reads the account from the backend with a fresh token (used after an admin approves the account). */
  refresh: () => Promise<void>
  updateName: (name: string) => Promise<void>
}

const Ctx = createContext<AuthState | null>(null)

const DEV_PROFILE: Me = { uid: 'apikey', email: null, display_name: 'Development (API key)', role: 'operator', status: 'active', auth_mode: 'apikey' }

export function useAuth(): AuthState {
  const v = useContext(Ctx)
  if (!v) throw new Error('useAuth must be used inside <AuthProvider>')
  return v
}

interface Props {
  children: ReactNode
  /** Injected in tests. In production the Firebase client is created lazily (the SDK is a separate chunk). */
  client?: AuthClient
  mode?: 'firebase' | 'apikey'
  missingConfig?: string[]
}

export function AuthProvider({ children, client: injected, mode = AUTH_MODE, missingConfig }: Props) {
  const missing = useMemo(() => missingConfig ?? (mode === 'firebase' && !injected ? missingFirebaseConfig() : []), [missingConfig, mode, injected])
  const initial: AuthPhase = mode === 'apikey' ? 'active' : missing.length ? 'misconfigured' : 'loading'
  const [phase, setPhase] = useState<AuthPhase>(initial)
  const [profile, setProfile] = useState<Me | null>(mode === 'apikey' ? DEV_PROFILE : null)
  const [identity, setIdentity] = useState<AuthIdentity | null>(null)
  const [error, setError] = useState<string | null>(null)
  const clientRef = useRef<AuthClient | null>(injected ?? null)
  const pendingName = useRef<string | undefined>(undefined)
  const seq = useRef(0)
  const lastUid = useRef<string | null>(null)

  const apply = useCallback((me: Me) => {
    setProfile(me)
    setError(null)
    setPhase(me.status === 'active' ? 'active' : me.status === 'pending' ? 'pending' : 'disabled')
  }, [])

  const bootstrap = useCallback(async (mine: number) => {
    try {
      const me = await api.session(pendingName.current)
      pendingName.current = undefined
      if (mine === seq.current) apply(me)
    } catch (e) {
      if (mine !== seq.current) return
      if (e instanceof ApiError && e.status === 401) { void clientRef.current?.signOut(); return }
      setError(e instanceof Error ? e.message : 'Could not reach the server.')
      setPhase('error')
    }
  }, [apply])

  useEffect(() => {
    if (mode !== 'firebase' || missing.length) return
    let off: (() => void) | undefined
    let cancelled = false
    ;(async () => {
      try {
        const client = clientRef.current ?? (clientRef.current = await createFirebaseAuthClient())
        if (cancelled) return
        setAuthHooks({
          getToken: (force) => client.getToken(force),
          onUnauthorized: () => { void client.signOut() },
          onAccountState: () => { void api.session().then(apply).catch(() => undefined) },
        })
        off = client.onChange((u) => {
          const mine = ++seq.current
          if (u?.uid !== lastUid.current) { useApp.getState().resetSession(); lastUid.current = u?.uid ?? null }
          setIdentity(u)
          if (!u) { setProfile(null); setError(null); setPhase('signed_out'); return }
          setPhase((p) => (p === 'active' || p === 'pending' ? p : 'loading'))
          void bootstrap(mine)
        })
      } catch {
        if (!cancelled) { setError('Could not initialise Firebase Authentication.'); setPhase('error') }
      }
    })()
    return () => { cancelled = true; off?.(); setAuthHooks(null) }
  }, [mode, missing.length, bootstrap, apply])

  const need = () => { if (!clientRef.current) throw new Error('Authentication is not ready.'); return clientRef.current }

  const value = useMemo<AuthState>(() => ({
    mode, phase, profile, identity, error, missingConfig: missing,
    isAdmin: profile?.role === 'admin' && profile.auth_mode === 'firebase' && phase === 'active',
    signIn: async (email, password, remember) => {
      try { await need().signIn(email.trim(), password, remember) } catch (e) { throw new Error(friendlyAuthError(e, 'login')) }
    },
    register: async (email, password, displayName) => {
      pendingName.current = displayName
      try { await need().register(email.trim(), password, displayName) } catch (e) { pendingName.current = undefined; throw new Error(friendlyAuthError(e, 'register')) }
    },
    signOut: async () => { if (mode === 'firebase') await need().signOut() },
    resetPassword: async (email) => {
      try { await need().resetPassword(email.trim()) } catch (e) {
        // Unknown e-mail is reported as success on purpose (no account enumeration).
        const code = typeof e === 'object' && e && 'code' in e ? String((e as { code: unknown }).code) : ''
        if (code === 'auth/user-not-found') return
        throw new Error(friendlyAuthError(e, 'reset'))
      }
    },
    refresh: async () => {
      if (mode !== 'firebase') return
      setError(null)
      try {
        await need().getToken(true)
        apply(await api.session())
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Could not refresh your account.')
        throw e
      }
    },
    updateName: async (name) => { apply(await api.updateMe(name)) },
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }), [mode, phase, profile, identity, error, missing, apply])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
