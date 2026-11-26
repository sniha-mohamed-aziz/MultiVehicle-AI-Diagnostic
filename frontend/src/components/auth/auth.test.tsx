import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './AuthProvider'
import { PublicOnly, RequireAdmin, RequireAuth } from './guards'
import Login from '@/pages/Login'
import SignUp from '@/pages/SignUp'
import ForgotPassword from '@/pages/ForgotPassword'
import Users from '@/pages/Users'
import { api, setAuthHooks } from '@/services/api'
import { checkPassword, friendlyAuthError, safeRedirect, type AuthClient, type AuthIdentity } from '@/lib/authClient'
import { missingFirebaseConfig } from '@/lib/firebase'
import { useApp } from '@/store/app'

/* ── fakes ─────────────────────────────────────────────────────────────── */
type Acct = { password: string; role: 'admin' | 'technician'; status: 'active' | 'pending' | 'disabled'; name: string }

function makeWorld(accounts: Record<string, Acct> = {}) {
  const w = {
    accounts, current: null as AuthIdentity | null, listeners: new Set<(u: AuthIdentity | null) => void>(),
    resetCalls: [] as string[], sessionBodies: [] as unknown[], authHeaders: [] as (string | null)[], forceCalls: 0, resetError: null as unknown,
    rejectAll401: false,
  }
  const emit = () => w.listeners.forEach((l) => l(w.current))
  const client: AuthClient = {
    onChange(cb) { w.listeners.add(cb); queueMicrotask(() => cb(w.current)); return () => w.listeners.delete(cb) },
    async signIn(email, password) {
      const a = w.accounts[email]
      if (!a || a.password !== password) throw Object.assign(new Error('x'), { code: 'auth/invalid-credential' })
      w.current = { uid: email, email, displayName: a.name }; emit()
    },
    async register(email, password, displayName) {
      if (w.accounts[email]) throw Object.assign(new Error('x'), { code: 'auth/email-already-in-use' })
      w.accounts[email] = { password, role: 'technician', status: 'pending', name: displayName }
      w.current = { uid: email, email, displayName }; emit()
    },
    async signOut() { w.current = null; emit() },
    async resetPassword(email) { w.resetCalls.push(email); if (w.resetError) throw w.resetError },
    async getToken(force) { if (force) w.forceCalls++; return w.current ? `tok:${w.current.uid}` : null },
  }
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const headers = (init?.headers ?? {}) as Record<string, string>
    const auth = headers.Authorization ?? null
    w.authHeaders.push(auth)
    const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
    const uid = auth?.startsWith('Bearer tok:') ? auth.slice(11) : null
    const acct = uid ? w.accounts[uid] : undefined
    const path = String(url).replace(/^\/api/, '')
    if (path.startsWith('/reports/verify')) return json(200, { valid: true })
    if (w.rejectAll401 || !acct) return json(401, { error: { code: 'unauthorized', message: 'Invalid or expired session.' } })
    if (path === '/auth/session') {
      w.sessionBodies.push(init?.body ? JSON.parse(String(init.body)) : {})
      return json(200, { uid, email: uid, display_name: acct.name, role: acct.role, status: acct.status, auth_mode: 'firebase' })
    }
    if (acct.status !== 'active') return json(403, { error: { code: 'account_pending', message: 'Awaiting approval.' } })
    if (path === '/admin/users') {
      if (acct.role !== 'admin') return json(403, { error: { code: 'forbidden', message: 'no' } })
      return json(200, [{ uid: 'new@x.tn', email: 'new@x.tn', display_name: 'New Tech', role: 'technician', status: 'pending', email_verified: false, created_at: null, last_sign_in: null }])
    }
    if (path.startsWith('/admin/activity')) return json(200, [])
    return json(200, {})
  })
  vi.stubGlobal('fetch', fetchMock)
  return { w, client, fetchMock }
}

const TECH: Acct = { password: 'Passw0rd1', role: 'technician', status: 'active', name: 'Tech One' }
const ADMIN: Acct = { password: 'Passw0rd1', role: 'admin', status: 'active', name: 'Boss' }

function App({ client, at = '/' }: { client: AuthClient; at?: string }) {
  return (
    <MemoryRouter initialEntries={[at]}>
      <AuthProvider client={client} mode="firebase">
        <Routes>
          <Route element={<PublicOnly />}>
            <Route path="/login" element={<Login />} />
            <Route path="/signup" element={<SignUp />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
          </Route>
          <Route element={<RequireAuth />}>
            <Route index element={<div>HOME-PROTECTED</div>} />
            <Route path="private" element={<div>PRIVATE-PAGE</div>} />
            <Route element={<RequireAdmin />}><Route path="admin/users" element={<Users />} /></Route>
          </Route>
        </Routes>
      </AuthProvider>
    </MemoryRouter>
  )
}

const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })

beforeEach(() => {
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false }))
})
afterEach(() => { cleanup(); setAuthHooks(null); vi.unstubAllGlobals(); useApp.setState({ activeVehicleId: null, selectedSpec: null, selectedYear: null }) })

/* ── tests ─────────────────────────────────────────────────────────────── */
describe('route protection', () => {
  it('redirects a signed-out visitor to the login page', async () => {
    const { client } = makeWorld()
    render(<App client={client} at="/private" />)
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeTruthy()
    expect(screen.queryByText('PRIVATE-PAGE')).toBeNull()
  })

  it('apikey (development) mode keeps the app open without a login', () => {
    render(<MemoryRouter><AuthProvider mode="apikey"><Routes><Route element={<RequireAuth />}><Route index element={<div>OPEN-APP</div>} /></Route></Routes></AuthProvider></MemoryRouter>)
    expect(screen.getByText('OPEN-APP')).toBeTruthy()
  })

  it('shows what is missing instead of pretending Firebase is connected', () => {
    render(<MemoryRouter><AuthProvider mode="firebase" missingConfig={['VITE_FIREBASE_API_KEY', 'VITE_FIREBASE_APP_ID']}><Routes><Route element={<RequireAuth />}><Route index element={<div>NO</div>} /></Route></Routes></AuthProvider></MemoryRouter>)
    expect(screen.getByRole('heading', { name: 'Firebase is not configured' })).toBeTruthy()
    expect(screen.getByText('VITE_FIREBASE_API_KEY')).toBeTruthy()
    expect(screen.queryByText('NO')).toBeNull()
  })
})

describe('login / logout', () => {
  it('signs in, sends the Firebase token as a Bearer header, and lands on the protected page', async () => {
    const { client, w } = makeWorld({ 'tech@x.tn': TECH })
    render(<App client={client} at="/login" />)
    await screen.findByRole('heading', { name: 'Sign in' })
    type('E-mail', 'tech@x.tn'); type('Password', 'Passw0rd1')
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText('HOME-PROTECTED')).toBeTruthy()
    expect(w.authHeaders.at(-1)).toBe('Bearer tok:tech@x.tn')
  })

  it('wrong credentials give one generic message (no account enumeration)', async () => {
    const { client } = makeWorld({ 'tech@x.tn': TECH })
    render(<App client={client} at="/login" />)
    await screen.findByRole('heading', { name: 'Sign in' })
    type('E-mail', 'ghost@x.tn'); type('Password', 'whatever1')
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect((await screen.findByRole('alert')).textContent).toBe('Incorrect e-mail or password.')
    type('E-mail', 'tech@x.tn'); type('Password', 'wrong-pass1')
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toBe('Incorrect e-mail or password.'))
  })

  it('requires both fields before calling Firebase', async () => {
    const { client, w } = makeWorld()
    render(<App client={client} at="/login" />)
    await screen.findByRole('heading', { name: 'Sign in' })
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect((await screen.findByRole('alert')).textContent).toMatch(/Enter your e-mail and password/)
    expect(w.current).toBeNull()
  })

  it('restores an existing session on load (persistent sessions) and signOut returns to login and clears session state', async () => {
    const { client, w } = makeWorld({ 'tech@x.tn': TECH })
    w.current = { uid: 'tech@x.tn', email: 'tech@x.tn', displayName: 'Tech One' }
    useApp.setState({ activeVehicleId: 42 })
    function Out() { return <button onClick={() => void client.signOut()}>logout</button> }
    render(<MemoryRouter initialEntries={['/']}><AuthProvider client={client} mode="firebase"><Routes>
      <Route element={<PublicOnly />}><Route path="/login" element={<Login />} /></Route>
      <Route element={<RequireAuth />}><Route index element={<><div>HOME-PROTECTED</div><Out /></>} /></Route></Routes></AuthProvider></MemoryRouter>)
    expect(await screen.findByText('HOME-PROTECTED')).toBeTruthy()
    fireEvent.click(screen.getByText('logout'))
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeTruthy()
    expect(useApp.getState().activeVehicleId).toBeNull() // the next user never inherits the previous selection
  })
})

describe('registration and approval', () => {
  it('validates the form before creating an account', async () => {
    const { client, w } = makeWorld()
    render(<App client={client} at="/signup" />)
    await screen.findByRole('heading', { name: 'Create your account' })
    type('Full name', 'A'); type('E-mail', 'nope'); type('Password', 'short'); type('Confirm password', 'different')
    fireEvent.click(screen.getByRole('button', { name: /create account/i }))
    expect(await screen.findByText('Enter your full name.')).toBeTruthy()
    expect(screen.getByText('Enter a valid e-mail address.')).toBeTruthy()
    expect(screen.getByText('Password does not meet the rules below.')).toBeTruthy()
    expect(screen.getByText('Passwords do not match.')).toBeTruthy()
    expect(Object.keys(w.accounts)).toHaveLength(0)
  })

  it('registers, provisions the account via the backend and shows the pending-approval screen', async () => {
    const { client, w } = makeWorld()
    render(<App client={client} at="/signup" />)
    await screen.findByRole('heading', { name: 'Create your account' })
    type('Full name', '  Sami   Ben Ali '); type('E-mail', 'sami@x.tn'); type('Password', 'Passw0rd1'); type('Confirm password', 'Passw0rd1')
    fireEvent.click(screen.getByRole('button', { name: /create account/i }))
    expect(await screen.findByRole('heading', { name: 'Awaiting approval' })).toBeTruthy()
    expect(w.sessionBodies[0]).toEqual({ display_name: 'Sami Ben Ali' })
    expect(w.accounts['sami@x.tn'].status).toBe('pending')
  })

  it('a pending user cannot reach protected pages, then gets in after an admin approves (Check again)', async () => {
    const { client, w } = makeWorld({ 'p@x.tn': { ...TECH, status: 'pending' } })
    w.current = { uid: 'p@x.tn', email: 'p@x.tn', displayName: 'P' }
    render(<App client={client} at="/private" />)
    expect(await screen.findByRole('heading', { name: 'Awaiting approval' })).toBeTruthy()
    expect(screen.queryByText('PRIVATE-PAGE')).toBeNull()
    w.accounts['p@x.tn'].status = 'active' // admin approves in the backend
    fireEvent.click(screen.getByRole('button', { name: /check again/i }))
    expect(await screen.findByText('PRIVATE-PAGE')).toBeTruthy()
    expect(w.forceCalls).toBeGreaterThan(0) // a fresh token was requested to pick up the new claims
  })

  it('shows a disabled-account screen', async () => {
    const { client, w } = makeWorld({ 'd@x.tn': { ...TECH, status: 'disabled' } })
    w.current = { uid: 'd@x.tn', email: 'd@x.tn', displayName: 'D' }
    render(<App client={client} at="/" />)
    expect(await screen.findByRole('heading', { name: 'Account disabled' })).toBeTruthy()
  })

  it('an e-mail already in use gives a non-revealing message', async () => {
    const { client } = makeWorld({ 'dup@x.tn': TECH })
    render(<App client={client} at="/signup" />)
    await screen.findByRole('heading', { name: 'Create your account' })
    type('Full name', 'Dup User'); type('E-mail', 'dup@x.tn'); type('Password', 'Passw0rd1'); type('Confirm password', 'Passw0rd1')
    fireEvent.click(screen.getByRole('button', { name: /create account/i }))
    expect((await screen.findByRole('alert')).textContent).toMatch(/cannot be used/)
  })
})

describe('password reset', () => {
  it('sends the reset e-mail and confirms neutrally', async () => {
    const { client, w } = makeWorld()
    render(<App client={client} at="/forgot-password" />)
    await screen.findByRole('heading', { name: 'Reset your password' })
    type('E-mail', ' tech@x.tn ')
    fireEvent.click(screen.getByRole('button', { name: /send reset link/i }))
    expect(await screen.findByRole('status')).toBeTruthy()
    expect(w.resetCalls).toEqual(['tech@x.tn'])
  })

  it('does not reveal whether the address has an account', async () => {
    const { client, w } = makeWorld()
    w.resetError = Object.assign(new Error('x'), { code: 'auth/user-not-found' })
    render(<App client={client} at="/forgot-password" />)
    await screen.findByRole('heading', { name: 'Reset your password' })
    type('E-mail', 'ghost@x.tn')
    fireEvent.click(screen.getByRole('button', { name: /send reset link/i }))
    expect((await screen.findByRole('status')).textContent).toMatch(/If an account exists/)
  })

  it('rejects an invalid address without calling Firebase', async () => {
    const { client, w } = makeWorld()
    render(<App client={client} at="/forgot-password" />)
    await screen.findByRole('heading', { name: 'Reset your password' })
    type('E-mail', 'bad'); fireEvent.click(screen.getByRole('button', { name: /send reset link/i }))
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(w.resetCalls).toHaveLength(0)
  })
})

describe('role-based access', () => {
  it('technicians are blocked from the admin page', async () => {
    const { client, w } = makeWorld({ 't@x.tn': TECH })
    w.current = { uid: 't@x.tn', email: 't@x.tn', displayName: 'T' }
    render(<App client={client} at="/admin/users" />)
    expect(await screen.findByRole('heading', { name: 'Administrators only' })).toBeTruthy()
    expect(screen.queryByText('New Tech')).toBeNull()
  })

  it('administrators can open the user-management page and see pending accounts', async () => {
    const { client, w } = makeWorld({ 'a@x.tn': ADMIN })
    w.current = { uid: 'a@x.tn', email: 'a@x.tn', displayName: 'Boss' }
    render(<App client={client} at="/admin/users" />)
    expect(await screen.findByText('New Tech')).toBeTruthy()
    expect(screen.getByRole('button', { name: /approve/i })).toBeTruthy()
  })
})

describe('api client', () => {
  it('never attaches credentials to the public verification endpoint', async () => {
    const { w } = makeWorld({ 't@x.tn': TECH })
    setAuthHooks({ getToken: async () => 'tok:t@x.tn' })
    await api.verify('ABCD-EFGH')
    expect(w.authHeaders.at(-1)).toBeNull()
  })

  it('retries once with a force-refreshed token on 401, then signs the user out', async () => {
    const { w } = makeWorld({ 't@x.tn': TECH })
    w.rejectAll401 = true
    const getToken = vi.fn(async () => 'tok:t@x.tn')
    const onUnauthorized = vi.fn()
    setAuthHooks({ getToken, onUnauthorized })
    await expect(api.vehicles()).rejects.toMatchObject({ status: 401 })
    expect(getToken).toHaveBeenNthCalledWith(1, false)
    expect(getToken).toHaveBeenNthCalledWith(2, true)
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
  })
})

describe('helpers', () => {
  it('safeRedirect only allows local paths', () => {
    expect(safeRedirect('/history')).toBe('/history')
    for (const bad of ['//evil.com', 'https://evil.com', 'javascript:alert(1)', undefined, '/login', 42]) expect(safeRedirect(bad)).toBe('/')
  })
  it('checkPassword enforces length, letter and digit', () => {
    expect(checkPassword('abc12345').ok).toBe(true)
    expect(checkPassword('abcdefgh').ok).toBe(false)
    expect(checkPassword('12345678').ok).toBe(false)
    expect(checkPassword('a1').ok).toBe(false)
  })
  it('friendlyAuthError is generic for login failures', () => {
    for (const code of ['auth/user-not-found', 'auth/wrong-password', 'auth/invalid-credential']) expect(friendlyAuthError({ code }, 'login')).toBe('Incorrect e-mail or password.')
    expect(friendlyAuthError({ code: 'auth/too-many-requests' })).toMatch(/Too many/)
    expect(friendlyAuthError(new Error('boom'))).toBe('Something went wrong. Please try again.')
  })
  it('missingFirebaseConfig flags empty values and placeholders', () => {
    expect(missingFirebaseConfig({})).toHaveLength(4)
    expect(missingFirebaseConfig({ VITE_FIREBASE_API_KEY: 'your-web-api-key', VITE_FIREBASE_AUTH_DOMAIN: 'your-project-id.firebaseapp.com', VITE_FIREBASE_PROJECT_ID: 'your-project-id', VITE_FIREBASE_APP_ID: 'your-app-id' })).toHaveLength(4)
    expect(missingFirebaseConfig({ VITE_FIREBASE_API_KEY: 'AIzaReal', VITE_FIREBASE_AUTH_DOMAIN: 'p.firebaseapp.com', VITE_FIREBASE_PROJECT_ID: 'p', VITE_FIREBASE_APP_ID: '1:2:web:3' })).toEqual([])
  })
})
