import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AlertOctagon, CarFront, ScanLine, ShieldAlert, ArrowRight } from 'lucide-react'
import { api } from '@/services/api'
import { useAsync } from '@/hooks/common'
import { VehicleViewer } from '@/components/vehicle3d/VehicleViewer'
import { ComponentInspector, EngineStatus, SensorCards, statusesOf } from '@/components/diag'
import { Button, Card, CountUp, DemoBadge, ErrorState, EmptyState, SeverityBadge, Skeleton, SourceBadge, useStaggerReveal } from '@/components/ui'
import { formatDate, timeAgo, vehicleLabel } from '@/lib/domain'
import type { ComponentId } from '@/types/api'

export default function Dashboard() {
  const { data, error, loading, reload } = useAsync(() => api.stats(), [])
  const [selected, setSelected] = useState<ComponentId | null>(null)
  const root = useStaggerReveal<HTMLDivElement>([!!data])

  if (error && !data) return <ErrorState error={error} onRetry={reload} />
  if (loading && !data) return <div className="space-y-4"><Skeleton className="h-[560px]" /><Skeleton className="h-32" /></div>
  if (!data) return null

  const latest = data.latest
  const v = latest?.vehicle
  const stats = [
    { label: 'Registered vehicles', value: data.total_vehicles, icon: CarFront, tone: 'text-volt-300' },
    { label: 'Diagnostic sessions', value: data.total_sessions, icon: ScanLine, tone: 'text-volt-300' },
    { label: 'Detected faults', value: data.detected_faults, icon: ShieldAlert, tone: 'text-warn' },
    { label: 'Critical alerts', value: data.critical_alerts, icon: AlertOctagon, tone: 'text-crit' },
  ]

  return (
    <div ref={root} className="space-y-6">
      <div data-reveal className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow mb-2">Diagnostic center</p>
          <h1 className="title-xl text-3xl text-white md:text-5xl">{v ? vehicleLabel({ brand: v.spec.brand, model: v.spec.model }) : 'Welcome to AutoDiag Pro'}</h1>
          <p className="mt-2 text-sm text-steel-300">{v ? 'Most recent diagnostic' : 'Register a vehicle and run your first diagnostic.'}</p>
        </div>
        <div className="flex items-center gap-2">
          {data.has_demo_data && <DemoBadge title="Some records are demo data (is_demo=true)">CONTAINS DEMO DATA</DemoBadge>}
          <Link to="/diagnostic"><Button><ScanLine size={16} />New diagnostic</Button></Link>
        </div>
      </div>

      {/* Cinematic hero */}
      <section data-reveal className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="relative">
          <VehicleViewer visual={v?.spec.visual ?? null} vehicleName={v ? vehicleLabel({ brand: v.spec.brand, model: v.spec.model }) : null}
            statuses={statusesOf(latest?.ai_result)} reveal={!!latest} recorded={v?.spec.supported_parameters.recorded} selected={selected} onSelect={setSelected}
            className="h-[460px] md:h-[600px]" />
          {v && (
            <div className="glass pointer-events-none absolute left-4 top-16 hidden w-60 rounded-2xl p-4 lg:block">
              <p className="eyebrow">Vehicle</p>
              <p className="mt-1 text-sm font-semibold text-white">{v.spec.brand} {v.spec.model}</p>
              <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                <dt className="text-steel-400">Year</dt><dd className="text-right text-steel-100">{v.manufacturing_year}</dd>
                <dt className="text-steel-400">Engine</dt><dd className="text-right text-steel-100">{v.spec.displacement_l.toFixed(1)} L {v.spec.engine_type}</dd>
                <dt className="text-steel-400">Fuel</dt><dd className="text-right text-steel-100">{v.spec.fuel_type}</dd>
                <dt className="text-steel-400">Plate</dt><dd className="text-right text-steel-100">{v.matricule}</dd>
              </dl>
            </div>
          )}
        </div>

        <div className="flex flex-col gap-4">
          <Card><EngineStatus empty={!latest} severity={latest?.severity} mode={latest?.ai_result.mode} flagged={latest?.fault_count} /></Card>
          <Card className="flex-1"><p className="eyebrow mb-3">Component inspector</p><ComponentInspector id={selected} diagnostic={latest} /></Card>
        </div>
      </section>

      {/* Counters */}
      <section data-reveal className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {stats.map((s) => (
          <Card key={s.label} className="!p-4">
            <div className="flex items-center justify-between"><p className="eyebrow">{s.label}</p><s.icon size={16} className={s.tone} /></div>
            <p className="readout mt-2 text-4xl text-white"><CountUp value={s.value} /></p>
          </Card>
        ))}
      </section>

      {/* Sensor monitoring */}
      <section data-reveal>
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold text-white">Sensor monitoring</h2>
          {latest ? <SourceBadge source={latest.data_source} /> : null}
          {latest && <span className="text-xs text-steel-400">{latest.sample_count} samples · {formatDate(latest.created_at)}</span>}
        </div>
        {latest && v ? <SensorCards samples={latest.samples} recorded={v.spec.supported_parameters.recorded} stats={latest.sensor_summary} />
          : <EmptyState title="No sensor data yet" text="Run a diagnostic to see sensor readings here. Nothing is shown until real or clearly-labelled simulated data exists." />}
      </section>

      <section data-reveal className="grid gap-4 xl:grid-cols-[1fr_1.1fr]">
        <Card>
          <div className="mb-3 flex items-center justify-between"><h2 className="text-lg font-semibold text-white">Recent diagnostics</h2><Link to="/history" className="flex items-center gap-1 text-xs text-volt-300 hover:text-volt-400">All history <ArrowRight size={12} /></Link></div>
          {data.recent.length === 0 ? <EmptyState title="No diagnostics yet" text="Completed sessions will appear here." /> : (
            <ul className="divide-y divide-white/[0.06]">
              {data.recent.map((r) => (
                <li key={r.id}><Link to={`/results/${r.id}`} className="flex items-center justify-between gap-3 py-3 transition hover:bg-white/[0.02]">
                  <div className="min-w-0"><p className="truncate text-sm font-medium text-white">{r.brand} {r.model} <span className="text-steel-400">· {r.matricule}</span></p>
                    <p className="text-xs text-steel-400">{timeAgo(r.created_at)}{r.is_demo ? ' · DEMO record' : ''}</p></div>
                  <SeverityBadge severity={r.severity} />
                </Link></li>
              ))}
            </ul>
          )}
        </Card>
        <Card>
          <h2 className="mb-1 text-lg font-semibold text-white">Diagnostic activity</h2>
          <p className="mb-3 text-xs text-steel-400">Sessions and flagged issues per month (last 6 months)</p>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.monthly} margin={{ left: -18, right: 8, top: 8 }}>
                <defs>
                  <linearGradient id="gS" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2d8cff" stopOpacity={0.45} /><stop offset="1" stopColor="#2d8cff" stopOpacity={0} /></linearGradient>
                  <linearGradient id="gF" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ff9f2e" stopOpacity={0.35} /><stop offset="1" stopColor="#ff9f2e" stopOpacity={0} /></linearGradient>
                </defs>
                <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                <XAxis dataKey="month" tick={{ fill: '#7c8594', fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fill: '#7c8594', fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ background: '#0e1013', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 12, fontSize: 12 }} />
                <Area type="monotone" dataKey="sessions" name="Sessions" stroke="#2d8cff" strokeWidth={2} fill="url(#gS)" />
                <Area type="monotone" dataKey="faults" name="Flagged issues" stroke="#ff9f2e" strokeWidth={2} fill="url(#gF)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </section>
    </div>
  )
}
