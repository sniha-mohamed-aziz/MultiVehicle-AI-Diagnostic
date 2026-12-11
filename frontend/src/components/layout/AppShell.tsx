import { Suspense } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { Activity, CarFront, FileText, History, LayoutDashboard, LogOut, Settings, ScanLine, UserCircle, Users, Gauge } from 'lucide-react'
import { useAuth } from '@/components/auth/AuthProvider'
import { useAsync, useDocumentMotionFlag, useReducedMotion } from '@/hooks/common'
import { api } from '@/services/api'
import { DemoBadge, ModelBadge, Skeleton } from '@/components/ui'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/vehicles', label: 'Vehicles', icon: CarFront },
  { to: '/diagnostic', label: 'Diagnostic', icon: ScanLine },
  { to: '/simulator/3d', label: '3D Simulator', icon: Gauge },
  { to: '/reports', label: 'Reports', icon: FileText },
  { to: '/history', label: 'History', icon: History },
  { to: '/settings', label: 'Settings', icon: Settings },
]

const ADMIN_NAV = { to: '/admin/users', label: 'Users', icon: Users, end: false }

function UserMenu() {
  const { profile, mode, signOut } = useAuth()
  if (!profile) return null
  const dev = mode === 'apikey'
  return (
    <div className="mt-4 border-t border-white/[0.06] pt-4">
      <NavLink to="/profile" className="flex items-center gap-3 rounded-xl px-2 py-2 text-left transition hover:bg-white/[0.04]">
        <UserCircle size={30} className="shrink-0 text-steel-300" />
        <span className="min-w-0 leading-tight">
          <span className="block truncate text-sm font-medium text-white">{profile.display_name || profile.email}</span>
          <span className="block truncate text-[11px] text-steel-400">{dev ? 'API-key dev mode' : profile.role === 'admin' ? 'Administrator' : 'Technician'}</span>
        </span>
      </NavLink>
      {!dev && <button onClick={() => void signOut()} className="mt-1 flex w-full items-center gap-2 rounded-xl px-3 py-2 text-sm text-steel-300 transition hover:bg-white/[0.04] hover:text-white"><LogOut size={16} />Sign out</button>}
    </div>
  )
}

export function Logo() {
  return (
    <div className="flex items-center gap-3">
      <div className="relative flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-volt-400 to-volt-500 glow-volt"><Activity size={18} className="text-white" /></div>
      <div className="leading-none"><p className="font-display text-xl font-bold tracking-wide text-white">AutoDiag <span className="text-volt-400">Pro</span></p><p className="eyebrow mt-1 !text-[9px]">AI engine diagnostics</p></div>
    </div>
  )
}

function HealthPill() {
  const { data, error } = useAsync(() => api.health(), [])
  if (error) return <span className="rounded-full border border-crit/40 bg-crit/10 px-3 py-1 text-[11px] font-semibold text-crit">API offline</span>
  if (!data) return <Skeleton className="h-6 w-24" />
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="flex items-center gap-1.5 rounded-full border border-ok/30 bg-ok/10 px-3 py-1 text-[11px] font-semibold text-ok"><span className="h-1.5 w-1.5 rounded-full bg-ok" />API online</span>
      {data.ai_mode === 'MODEL' && <ModelBadge>AI: ML (SIMULATION)</ModelBadge>}
      {data.ai_mode === 'DEMO' && <DemoBadge title="No trained AI model is integrated yet">AI: DEMO</DemoBadge>}
    </div>
  )
}

export function AppShell() {
  useDocumentMotionFlag()
  const { isAdmin, mode, signOut } = useAuth()
  const nav = isAdmin ? [...NAV.slice(0, 6), ADMIN_NAV, NAV[6]] : NAV
  const loc = useLocation()
  const reduced = useReducedMotion()
  return (
    <div className="min-h-dvh md:grid md:grid-cols-[232px_1fr]">
      <aside className="no-print sticky top-0 hidden h-dvh flex-col border-r border-white/[0.06] bg-ink-900/70 px-4 py-6 md:flex">
        <Logo />
        <div className="hairline my-6" />
        <nav className="flex flex-1 flex-col gap-1" aria-label="Main">
          {nav.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) =>
              `group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${isActive ? 'bg-white/[0.06] text-white' : 'text-steel-300 hover:bg-white/[0.04] hover:text-white'}`}>
              {({ isActive }) => (<>
                {isActive && <motion.span layoutId="nav-pill" className="absolute inset-y-2 left-0 w-[3px] rounded-full bg-volt-400" style={{ boxShadow: '0 0 12px #58a6ff' }} />}
                <Icon size={18} className={isActive ? 'text-volt-400' : ''} />{label}
              </>)}
            </NavLink>
          ))}
        </nav>
        <HealthPill />
        <UserMenu />
      </aside>

      <div className="min-w-0 pb-24 md:pb-0">
        <header className="no-print flex items-center justify-between gap-2 px-4 py-4 md:hidden"><Logo />
          <div className="flex items-center gap-2"><HealthPill />
            <NavLink to="/profile" aria-label="Profile" className="text-steel-300"><UserCircle size={26} /></NavLink>
            {mode === 'firebase' && <button aria-label="Sign out" onClick={() => void signOut()} className="text-steel-300"><LogOut size={20} /></button>}
          </div></header>
        <AnimatePresence mode="wait" initial={false}>
          <motion.main key={loc.pathname} className="mx-auto w-full max-w-[1500px] px-4 pb-10 pt-2 md:px-8 md:pt-8"
            initial={reduced ? false : { opacity: 0, y: 14, filter: 'blur(4px)' }} animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
            exit={reduced ? undefined : { opacity: 0, y: -8 }} transition={{ duration: 0.38, ease: [0.22, 1, 0.36, 1] }}>
            <Suspense fallback={<Skeleton className="h-96 w-full" />}><Outlet /></Suspense>
          </motion.main>
        </AnimatePresence>
      </div>

      <nav className="no-print glass fixed inset-x-3 bottom-3 z-40 flex justify-around rounded-2xl p-1.5 md:hidden" aria-label="Main (mobile)">
        {(isAdmin ? [...NAV.slice(0, 4), ADMIN_NAV, NAV[5]] : [NAV[0], NAV[1], NAV[2], NAV[3], NAV[6]]).map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} className={({ isActive }) => `flex flex-1 flex-col items-center gap-0.5 rounded-xl py-2 text-[10px] ${isActive ? 'bg-white/10 text-white' : 'text-steel-400'}`}>
            <Icon size={18} />{label}
          </NavLink>
        ))}
      </nav>
    </div>
  )
}



