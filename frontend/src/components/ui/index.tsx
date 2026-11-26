import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react'
import { gsap } from 'gsap'
import { AlertTriangle, FlaskConical, Inbox, RefreshCw } from 'lucide-react'
import { DATA_SOURCE_META, SEVERITY_META } from '@/lib/domain'
import { useReducedMotion } from '@/hooks/common'
import type { Severity } from '@/types/api'

export function Card({ children, className = '', ...rest }: { children: ReactNode; className?: string } & React.HTMLAttributes<HTMLDivElement>) {
  return <div className={`surface p-5 ${className}`} {...rest}>{children}</div>
}

export function PageHeader({ eyebrow, title, subtitle, actions }: { eyebrow?: string; title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        {eyebrow && <p className="eyebrow mb-2">{eyebrow}</p>}
        <h1 className="title-xl text-3xl text-white md:text-4xl">{title}</h1>
        {subtitle && <p className="mt-2 max-w-2xl text-sm text-steel-300">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  )
}

export function Button({ variant = 'primary', className = '', ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'ghost' | 'danger' }) {
  const base = 'inline-flex h-11 items-center justify-center gap-2 rounded-full px-5 text-sm font-semibold transition active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-45'
  const v = variant === 'primary' ? 'bg-volt-500 text-white glow-volt hover:bg-volt-400' : variant === 'danger' ? 'bg-crit/90 text-white hover:bg-crit' : 'border border-white/15 text-steel-100 hover:border-white/30 hover:bg-white/5'
  return <button className={`${base} ${v} ${className}`} {...p} />
}

export function SeverityBadge({ severity, className = '' }: { severity: Severity; className?: string }) {
  const m = SEVERITY_META[severity]
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ${className}`} style={{ color: m.color, background: `${m.color}1c`, border: `1px solid ${m.color}44` }}>
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: m.color }} />{m.label}
    </span>
  )
}

export function DemoBadge({ children = 'DEMO', title }: { children?: ReactNode; title?: string }) {
  return (
    <span title={title} className="inline-flex items-center gap-1 rounded-full border border-warn/40 bg-warn/10 px-2.5 py-1 text-[10px] font-bold tracking-widest text-warn">
      <FlaskConical size={11} />{children}
    </span>
  )
}

export function ModelBadge({ children = 'ML · SIMULATION-TRAINED', title = 'Model trained only on simulated data; never validated on a real vehicle; scores are not calibrated probabilities.' }: { children?: ReactNode; title?: string }) {
  return (
    <span title={title} className="inline-flex items-center gap-1 rounded-full border border-volt-400/40 bg-volt-500/10 px-2.5 py-1 text-[10px] font-bold tracking-widest text-volt-300">
      <FlaskConical size={11} />{children}
    </span>
  )
}

export function SourceBadge({ source }: { source: string }) {
  const m = DATA_SOURCE_META[source as keyof typeof DATA_SOURCE_META]
  return <span title={m?.hint} className="inline-flex rounded-full border border-volt-400/40 bg-volt-500/10 px-2.5 py-1 text-[10px] font-bold tracking-widest text-volt-300">{m?.label ?? source.toUpperCase()}</span>
}

export function Skeleton({ className = '' }: { className?: string }) { return <div className={`skeleton ${className}`} /> }

export function ErrorState({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <Card className="flex flex-col items-start gap-3 border-crit/30">
      <div className="flex items-center gap-2 text-crit"><AlertTriangle size={18} /><b>Something went wrong</b></div>
      <p className="text-sm text-steel-300">{error.message}</p>
      {onRetry && <Button variant="ghost" onClick={onRetry}><RefreshCw size={14} />Retry</Button>}
    </Card>
  )
}

export function EmptyState({ title, text, action }: { title: string; text: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-white/10 px-6 py-12 text-center">
      <Inbox className="text-steel-400" size={28} />
      <p className="font-semibold text-white">{title}</p>
      <p className="max-w-sm text-sm text-steel-400">{text}</p>
      {action}
    </div>
  )
}

/** Count-up driven by GSAP; jumps straight to the value under reduced motion. */
export function CountUp({ value, decimals = 0, className = '' }: { value: number; decimals?: number; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null)
  const reduced = useReducedMotion()
  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (reduced) { el.textContent = value.toFixed(decimals); return }
    const o = { v: Number(el.dataset.v ?? 0) }
    const tw = gsap.to(o, { v: value, duration: 1.1, ease: 'power3.out', onUpdate: () => { el.textContent = o.v.toFixed(decimals); el.dataset.v = String(o.v) } })
    return () => { tw.kill() }
  }, [value, decimals, reduced])
  return <span ref={ref} className={className}>{value.toFixed(decimals)}</span>
}

/** Staggered entrance for direct children marked with [data-reveal]. */
export function useStaggerReveal<T extends HTMLElement>(deps: unknown[] = []) {
  const ref = useRef<T>(null)
  const reduced = useReducedMotion()
  useLayoutEffect(() => {
    if (reduced || !ref.current) return
    const ctx = gsap.context(() => {
      gsap.from('[data-reveal]', { y: 18, opacity: 0, duration: 0.7, ease: 'power3.out', stagger: 0.07, clearProps: 'all' })
    }, ref)
    return () => ctx.revert()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reduced, ...deps])
  return ref
}

export function Sparkline({ values, color = '#58a6ff', height = 30 }: { values: number[]; color?: string; height?: number }) {
  if (values.length < 2) return <div style={{ height }} className="text-[10px] text-steel-400">—</div>
  const min = Math.min(...values), max = Math.max(...values), span = max - min || 1
  const w = 100
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * w},${height - 3 - ((v - min) / span) * (height - 6)}`).join(' ')
  return (
    <svg viewBox={`0 0 ${w} ${height}`} preserveAspectRatio="none" className="w-full" style={{ height }} aria-hidden>
      <polyline points={pts} fill="none" stroke={color} strokeWidth="1.6" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
    </svg>
  )
}
