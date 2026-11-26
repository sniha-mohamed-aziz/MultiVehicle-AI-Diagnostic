import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { safeRedirect } from '@/lib/authClient'
import { useAuth } from './AuthProvider'
import { AuthErrorScreen, ConfigMissing, DisabledScreen, Forbidden, FullScreenLoader, PendingScreen } from './AuthShell'

/** Everything inside requires an ACTIVE, signed-in account. Pending/disabled/error get dedicated screens. */
export function RequireAuth() {
  const a = useAuth()
  const loc = useLocation()
  switch (a.phase) {
    case 'loading': return <FullScreenLoader />
    case 'misconfigured': return <ConfigMissing missing={a.missingConfig} />
    case 'error': return <AuthErrorScreen />
    case 'signed_out': return <Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />
    case 'pending': return <PendingScreen />
    case 'disabled': return <DisabledScreen />
    default: return <Outlet />
  }
}

export function RequireAdmin() {
  const { isAdmin } = useAuth()
  return isAdmin ? <Outlet /> : <Forbidden />
}

/** Login / signup / forgot-password: signed-in users are sent on to the app. */
export function PublicOnly() {
  const a = useAuth()
  const loc = useLocation()
  if (a.phase === 'misconfigured') return <ConfigMissing missing={a.missingConfig} />
  if (a.phase === 'loading') return <FullScreenLoader />
  if (a.phase === 'active' || a.phase === 'pending' || a.phase === 'disabled') {
    return <Navigate to={safeRedirect((loc.state as { from?: string } | null)?.from)} replace />
  }
  return <Outlet />
}
